"""Check that statements still run, and in the order they ran in."""

from collections import defaultdict
from collections.abc import Iterator

from moveproof._effects import acts
from moveproof._origins import Origins
from moveproof._pairing import Pairs
from moveproof.constants import REORDERED, UNLOADED, UNNAMED
from moveproof.models import Imported, Statement

type Found = tuple[str, Statement, Statement, str]


def _label(statement: Statement) -> str:
    """Name a statement in a finding about another one.

    Args:
        statement: A top-level statement.

    Returns:
        Its name or a placeholder, with its first line.
    """
    return f"{statement.name or UNNAMED} ({statement.text.splitlines()[0]})"


def _together(same: Pairs) -> Iterator[Found]:
    """Find statements that overtook one they share both their old and new module with.

    Args:
        same: Pairs with identical trees from the changed modules.

    Yields:
        The kind, both sides of a pair and what now runs first.
    """
    latest: dict[tuple[str, str], Statement] = {}
    for old, new in sorted(same, key=lambda pair: (pair[1].path, pair[1].position)):
        ahead = latest.get((old.path, new.path))
        if ahead and old.position < ahead.position:
            yield REORDERED, old, new, f"now runs after {_label(ahead)}"
        else:
            latest[old.path, new.path] = old


def _later(statement: Statement, imports: tuple[Imported, ...]) -> list[Imported]:
    """List the imports of a module body that run after a statement.

    Args:
        statement: A top-level statement.
        imports: Body imports of its module.

    Returns:
        The ones below it.
    """
    return [item for item in imports if item.line > statement.line]


def _imports(
    same: Pairs, moved: dict[str, str], before: Origins, after: Origins
) -> Iterator[Found]:
    """Find statements with other imports running after them than before.

    An import that brings back a name its module used to define may stand anywhere, as long
    as every statement that ran after the definition still runs after the import.

    Args:
        same: Pairs with identical trees from the changed modules.
        moved: Where the names of paired statements are bound now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        The kind, both sides of a pair and what changed below it.
    """
    defined = {(old.module, name): old.position for old, _ in same for name in old.binds}
    for old, new in same:
        returned, others = [], []
        for item in _later(new, after.table(new.module).imports):
            came_back = moved.get(f"{new.module}.{item.local}") == after.of(new.module, item.local)
            (returned if came_back else others).append(item)
        was = [(item.loads, item.local) for item in _later(old, before.table(old.module).imports)]
        if was != [(item.loads, item.local) for item in others]:
            yield REORDERED, old, new, "the imports that run after it changed"
        for item in returned:
            if (
                old.module == new.module
                and defined.get((old.module, item.local), -1) < old.position
            ):
                yield (
                    REORDERED,
                    old,
                    new,
                    f"now runs before the import that brings back {item.local}",
                )


def _loaded_at(source: str, target: str, after: Origins) -> int | None:
    """Find where a module's body first loads another module.

    Args:
        source: Module whose body is read.
        target: Module that has to be loaded.
        after: Origins of the head revision.

    Returns:
        Line of the first body import that loads the target, directly or through what it
        imports in turn, or nothing.
    """
    lines = [i.line for i in after.table(source).imports if target in after.loads(i.loads)]
    return min(lines, default=None)


def _carried(source: str, target: str, before: Origins, after: Origins) -> bool:
    """Check that whatever imported a module now loads the module its statement went to.

    Args:
        source: Module the statement left.
        target: Module it lives in now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Returns:
        True when the source had importers and each of them still exists and loads the target.
    """
    importers = [
        name
        for name in before.modules
        if name != source
        and any(source in before.loads(i.loads) for i in before.table(name).imports)
    ]
    return bool(importers) and all(
        _loaded_at(name, target, after) is not None for name in importers
    )


def _effects(same: Pairs, before: Origins, after: Origins) -> Iterator[Found]:
    """Find statements that act on import and no longer run when, or where, they did.

    A statement that left its module runs when that module imports its new home. Without
    such an import it runs only if everything that imported the old module loads the new one,
    and then only a module with nothing else that acts can vouch for the order.

    Args:
        same: Pairs with identical trees from the changed modules.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        The kind, both sides of a pair and what the proof could not place.
    """
    sources: defaultdict[str, Pairs] = defaultdict(list)
    for old, new in sorted(same, key=lambda pair: pair[0].position):
        if acts(old, before):
            sources[old.module].append((old, new))
    for source, pairs in sources.items():
        stayed = any(new.module == source for _, new in pairs)
        latest: tuple[int, Statement] | None = None
        for old, new in pairs:
            at = new.line if new.module == source else _loaded_at(source, new.module, after)
            if at is None and not _carried(source, new.module, before, after):
                detail = f"nothing that imported {source} imports {new.module}, so it may never run"
                yield UNLOADED, old, new, detail
            elif at is None and stayed:
                yield REORDERED, old, new, f"{source} no longer imports it, so its turn is unknown"
            elif at is not None and latest and new.path != latest[1].path and at <= latest[0]:
                yield REORDERED, old, new, f"now runs before {_label(latest[1])}"
            elif at is not None and (not latest or at >= latest[0]):
                latest = (at, new)


def disorder(
    same: Pairs, moved: dict[str, str], before: Origins, after: Origins
) -> Iterator[Found]:
    """Find statements that no longer run in the order they had, or may not run at all.

    Args:
        same: Pairs with identical trees from the changed modules.
        moved: Where the names of paired statements are bound now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        The kind of finding, both sides of a pair and the evidence.
    """
    yield from _together(same)
    yield from _imports(same, moved, before, after)
    yield from _effects(same, before, after)
