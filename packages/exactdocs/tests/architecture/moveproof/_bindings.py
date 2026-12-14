"""Compare what each unchanged statement reads from its module before and after."""

from collections.abc import Iterator

from moveproof._origins import Origins
from moveproof._pairing import Pairs
from moveproof._reads import inner_imports, names
from moveproof.constants import BUILTIN, FUTURE, UNRESOLVED
from moveproof.models import Statement


def translation(pairs: Pairs) -> dict[str, str]:
    """Map the names paired statements bound to where the same statements bind them now.

    Args:
        pairs: Every pair of statements, changed ones included.

    Returns:
        Dotted paths before the change, each with its path after it.
    """
    return {
        f"{old.module}.{name}": f"{new.module}.{name}"
        for old, new in pairs
        for name in set(old.binds) & set(new.binds)
    }


def translate(moved: dict[str, str], origin: str) -> str:
    """Rewrite a base origin so a definition that moved still counts as the same one.

    Args:
        moved: Result of ``translation``.
        origin: A dotted path resolved in the base revision.

    Returns:
        The path the same definition has at the head, or the origin when it did not move.
    """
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
        it led to and what it leads to now.
    """
    read, _, chains = names(old)
    for name in sorted(read):
        yield name, translate(moved, before.of(old.module, name)), after.of(new.module, name)
    for chain in sorted(chains):
        root, _, rest = chain.partition(".")
        start, start_now = before.of(old.module, root), after.of(new.module, root)
        if translate(moved, start) == start_now and start not in {BUILTIN, UNRESOLVED}:
            was = translate(moved, before.index.resolve(f"{start}.{rest}"))
            yield chain, was, after.index.resolve(f"{start_now}.{rest}")
    for dotted in sorted(before.plain_imports(old.module) - after.plain_imports(new.module)):
        if "." in dotted and dotted.partition(".")[0] in read:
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
        A global it writes, an import inside it or the compiler features of its module, with
        what it led to and what it leads to now.
    """
    for name in sorted(names(old)[1]):
        yield f"global {name}", translate(moved, f"{old.module}.{name}"), f"{new.module}.{name}"
    targets = zip(inner_imports(old, old.package), inner_imports(new, new.package), strict=True)
    for (text, wanted), (_, wanted_now) in targets:
        yield text, translate(moved, before.index.resolve(wanted)), after.index.resolve(wanted_now)
    yield FUTURE, before.futures(old.module), after.futures(new.module)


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
            for label, was, now in taken
            if was != now or UNRESOLVED in {was, now}
        ]
        if changes:
            yield old, new, "\n".join(changes)
