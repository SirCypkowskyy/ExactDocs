"""Check that statements still run, and in the order they ran in."""

from collections import defaultdict
from collections.abc import Iterator

from moveproof._bindings import translate
from moveproof._effects import acts, reads_state
from moveproof._origins import Origins
from moveproof.constants import UNNAMED
from moveproof.kinds import Kind
from moveproof.models import Finding, Imported, Lead, Moves, Origin, Pairs, Statement


def _label(statement: Statement) -> str:
    """Name a statement in a finding about another one.

    Args:
        statement: A top-level statement.

    Returns:
        Its name or a placeholder, with its first line.
    """
    return f"{statement.name or UNNAMED} ({statement.text.splitlines()[0]})"


def _together(same: Pairs) -> Iterator[Finding]:
    """Find statements that overtook one they share both their old and new module with.

    Args:
        same: Pairs with identical trees from the changed modules.

    Yields:
        One finding per statement that now runs after one it ran before.
    """
    latest: dict[tuple[str, str], Statement] = {}
    for old, new in sorted(same, key=lambda pair: (pair[1].path, pair[1].position)):
        ahead = latest.get((old.path, new.path))
        if ahead and old.position < ahead.position:
            yield Finding.of(Kind.REORDERED, old, new, f"now runs after {_label(ahead)}")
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


def _imports(same: Pairs, moved: Moves, before: Origins, after: Origins) -> Iterator[Finding]:
    """Find statements with other imports running after them than before.

    An import that brings back a name its module used to define may stand anywhere, as long
    as every statement that ran after the definition still runs after the import.

    Args:
        same: Pairs with identical trees from the changed modules.
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per statement and thing that changed below it.
    """
    defined = {(old.module, name): old.position for old, _ in same for name in old.binds}
    for old, new in same:
        returned, others = [], []
        for item in _later(new, after.table(new.module).imports):
            own = f"{new.module}.{item.local}"
            came_back = own in moved.names and after.of(new.module, item.local) == translate(
                moved, Origin(kind=Lead.PATH, path=own)
            )
            (returned if came_back else others).append(item)
        was = [
            (translate(moved, Origin(kind=Lead.PATH, path=item.loads)), item.local)
            for item in _later(old, before.table(old.module).imports)
        ]
        if was != [(Origin(kind=Lead.PATH, path=item.loads), item.local) for item in others]:
            yield Finding.of(Kind.REORDERED, old, new, "the imports that run after it changed")
        for item in returned:
            if (
                old.module == new.module
                and defined.get((old.module, item.local), -1) < old.position
            ):
                detail = f"now runs before the import that brings back {item.local}"
                yield Finding.of(Kind.REORDERED, old, new, detail)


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


def _unloaded(source: str, target: str, moved: Moves, before: Origins, after: Origins) -> str:
    """Say why a statement that left a module may no longer run.

    Args:
        source: Module the statement left.
        target: Module it lives in now, which the source does not import.
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Returns:
        Which importers of the source no longer load the target; that nothing imported the
        source, unless all of it went to the target, which whatever loaded it by name still
        has to load; or an empty string when every importer still loads it. An importer
        whose file is gone is looked for in the modules its file or its statements went to.
    """
    importers = before.importers(source)
    lost = []
    for name in sorted(importers):
        kept = name in after.modules and after.modules[name].path == before.modules[name].path
        now = {name} if kept else {name, *moved.homes.get(name, ())}
        if all(_loaded_at(module, target, after) is None for module in now):
            lost.append(name)
    if lost:
        who = f"{lost[0]} and {len(lost) - 1} more do" if lost[1:] else f"{lost[0]} does"
        return f"{who} not load {target} as importing {source} did, so it may never run"
    if not importers and (source in after.modules or moved.homes.get(source) != {target}):
        return f"nothing imported {source}, so nothing shows that {target} is loaded"
    return ""


def _turn(source: str, new: Statement, after: Origins) -> int | None:
    """Find when a statement runs while its old module is imported.

    Args:
        source: Module the statement was in.
        new: The statement at the head.
        after: Origins of the head revision.

    Returns:
        Its own line if it stayed, the line of the import that loads its new module if it
        left, or nothing when the old module does not load it.
    """
    return new.line if new.module == source else _loaded_at(source, new.module, after)


def _effects(same: Pairs, moved: Moves, before: Origins, after: Origins) -> Iterator[Finding]:
    """Find statements that act on import and no longer run when, or where, they did.

    A statement that left its module runs when that module imports its new home. Without
    such an import it runs only if everything that imported the old module loads the new one,
    and then only a module with nothing else that acts can vouch for the order.

    Args:
        same: Pairs with identical trees from the changed modules.
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per statement the proof could not place.
    """
    sources: defaultdict[str, Pairs] = defaultdict(list)
    for old, new in sorted(same, key=lambda pair: pair[0].position):
        if acts(old, before):
            sources[old.module].append((old, new))
    for source, pairs in sources.items():
        stayed = any(new.module == source for _, new in pairs)
        latest: tuple[int, Statement] | None = None
        for old, new in pairs:
            at = _turn(source, new, after)
            if at is None and (detail := _unloaded(source, new.module, moved, before, after)):
                yield Finding.of(Kind.UNLOADED, old, new, detail)
            elif at is None and stayed:
                detail = f"{source} no longer imports it, so its turn is unknown"
                yield Finding.of(Kind.REORDERED, old, new, detail)
            elif at is not None and latest and new.path != latest[1].path and at <= latest[0]:
                yield Finding.of(Kind.REORDERED, old, new, f"now runs before {_label(latest[1])}")
            elif at is not None and (not latest or at >= latest[0]):
                latest = (at, new)


def _readers(same: Pairs, before: Origins, after: Origins) -> Iterator[Finding]:
    """Find statements that read state on import before the statements that fill it.

    A definition such as ``SUPPORTED = frozenset(PARSERS)`` evaluates a module-level name
    when it runs. Every statement that acted above it in its old module has to run before
    it still, which only the imports of that module can show once the two are apart.

    Args:
        same: Pairs with identical trees from the changed modules.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per such statement, naming the first statement it may now overtake.
    """
    ahead: defaultdict[str, list[Statement]] = defaultdict(list)
    for old, new in sorted(same, key=lambda pair: pair[0].position):
        actors = ahead[old.module]
        if acts(old, before):
            actors.append(new)
        elif any(actor.path != new.path for actor in actors) and reads_state(old, before):
            at = _turn(old.module, new, after)
            turns = [(_turn(old.module, a, after), a) for a in actors if a.path != new.path]
            late = [a for turn, a in turns if at is None or turn is None or at <= turn]
            if late:
                detail = f"reads state on import and may now run before {_label(late[0])}"
                yield Finding.of(Kind.REORDERED, old, new, detail)


def disorder(same: Pairs, moved: Moves, before: Origins, after: Origins) -> Iterator[Finding]:
    """Find statements that no longer run in the order they had, or may not run at all.

    Args:
        same: Pairs with identical trees from the changed modules.
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per statement and piece of evidence.
    """
    yield from _together(same)
    yield from _imports(same, moved, before, after)
    yield from _effects(same, moved, before, after)
    yield from _readers(same, before, after)
