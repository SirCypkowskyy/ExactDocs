"""Compare what each unchanged statement reads from its module before and after."""

from collections import defaultdict
from collections.abc import Iterator

from moveproof._effects import is_logger, own_logger
from moveproof._origins import Origins
from moveproof._pairing import Pairs
from moveproof._scan import imports, scan
from moveproof.constants import BUILTIN, FUTURE, SEVERAL, UNRESOLVED
from moveproof.models import Statement


def translation(pairs: Pairs) -> dict[str, str]:
    """Map the names paired statements bound to where the same statements bind them now.

    Args:
        pairs: Every pair of statements, changed ones included.

    Returns:
        Dotted paths before the change, each with its path after it. A name whose statements
        went to several modules leads to all of them, which no reader can match.
    """
    found: defaultdict[str, set[str]] = defaultdict(set)
    for old, new in pairs:
        for name in old.binds & new.binds:
            found[f"{old.module}.{name}"].add(f"{new.module}.{name}")
    return {origin: SEVERAL.join(sorted(targets)) for origin, targets in found.items()}


def translate(moved: dict[str, str], origin: str) -> str:
    """Rewrite a base origin so a definition that moved still counts as the same one.

    Args:
        moved: Result of ``translation``.
        origin: An origin resolved in the base revision.

    Returns:
        The origin the same definition has at the head, or the origin when it did not move.
    """
    if SEVERAL in origin:
        return SEVERAL.join(sorted(translate(moved, part) for part in origin.split(SEVERAL)))
    parts = origin.split(".")
    for end in range(len(parts), 0, -1):
        if target := moved.get(".".join(parts[:end])):
            return ".".join([target, *parts[end:]])
    return origin


def _names_taken(
    old: Statement, new: Statement, moved: dict[str, str], before: Origins, after: Origins
) -> Iterator[tuple[str, str, str]]:
    """Resolve the names one statement reads, on both sides.

    Args:
        old: The statement at the base.
        new: The same statement at the head.
        moved: Result of ``translation``.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        A name, an attribute of a name or a submodule import its reader relies on, with what
        it led to and what it leads to now. The logger a module creates for itself counts as
        the same logger in whichever module the statement stands.
    """
    names = scan(old.nodes[0])
    logger = is_logger(old.module, old.nodes[0], before)
    maybe = {name for name in names.maybe if before.of(old.module, name) != UNRESOLVED}
    read = (names.read | maybe) - ({"__name__"} if logger else set())
    for name in sorted(read):
        now = after.of(new.module, name)
        own = own_logger(old.module, name, before) and own_logger(new.module, name, after)
        yield name, now if own else translate(moved, before.of(old.module, name)), now
    for dotted in sorted(names.chains):
        root, _, rest = dotted.partition(".")
        start, start_now = before.of(old.module, root), after.of(new.module, root)
        followed = root in read and start not in {BUILTIN, UNRESOLVED}
        if followed and translate(moved, start) == start_now:
            was = translate(moved, before.resolve(f"{start}.{rest}"))
            yield dotted, was, after.resolve(f"{start_now}.{rest}")
    for dotted in sorted(before.table(old.module).plain - after.table(new.module).plain):
        if dotted.partition(".")[0] in read:
            yield f"import {dotted}", "loaded", "gone"


def _context_taken(
    old: Statement, new: Statement, moved: dict[str, str], before: Origins, after: Origins
) -> Iterator[tuple[str, str, str]]:
    """Resolve what else one statement takes from where it stands, on both sides.

    Args:
        old: The statement at the base.
        new: The same statement at the head.
        moved: Result of ``translation``.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        A global it writes, an import inside it with the attributes read from what it
        imports, or the compiler features of its module, with what each led to and leads to.
    """
    names = scan(old.nodes[0])
    for name in sorted(names.written):
        yield f"global {name}", translate(moved, f"{old.module}.{name}"), f"{new.module}.{name}"
    inner = zip(imports(old.nodes[0], old.package), imports(new.nodes[0], new.package), strict=True)
    for was, now in inner:
        yield was.text, translate(moved, before.resolve(was.loads)), after.resolve(now.loads)
        for dotted in sorted(names.chains):
            root, _, rest = dotted.partition(".")
            if root == was.local:
                led = translate(moved, before.resolve(f"{was.target}.{rest}"))
                yield dotted, led, after.resolve(f"{now.target}.{rest}")
    yield FUTURE, before.table(old.module).futures, after.table(new.module).futures


def rebindings(
    same: Pairs, moved: dict[str, str], before: Origins, after: Origins
) -> Iterator[tuple[Statement, Statement, str]]:
    """Find unchanged statements whose module gives them something else than before.

    Args:
        same: Pairs with identical trees, from every module.
        moved: Result of ``translation``.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        Both sides of a pair and one ``name: origin -> origin`` line per binding that changed
        or cannot be followed.
    """
    for old, new in same:
        taken = [
            *_names_taken(old, new, moved, before, after),
            *_context_taken(old, new, moved, before, after),
        ]
        changes = [
            f"{label}: {was} -> {now}"
            for label, was, now in dict.fromkeys(taken)
            if was != now or UNRESOLVED in {was, now}
        ]
        if changes:
            yield old, new, "\n".join(changes)
