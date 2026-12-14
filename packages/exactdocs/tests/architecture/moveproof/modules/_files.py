"""Compare what a file is to the import system: a package, its docstring and its encoding."""

from collections.abc import Iterator
from pathlib import PurePosixPath

from moveproof._bindings import counterparts
from moveproof._origins import Origins
from moveproof.kinds import Kind
from moveproof.models import Finding, Moves


def _packages(before: Origins, after: Origins) -> Iterator[Finding]:
    """Find packages that gained or lost their ``__init__.py`` around their modules.

    Args:
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per package that is a regular one on one side only.
    """
    for name in sorted(before.modules.keys() ^ after.modules.keys()):
        has, lacks = (before, after) if name in before.modules else (after, before)
        path = PurePosixPath(has.modules[name].path)
        if path.stem == "__init__" and any(m.startswith(f"{name}.") for m in lacks.modules):
            lost = has is before
            yield Finding(
                kind=Kind.VANISHED if lost else Kind.APPEARED,
                name=name,
                base=str(path) if lost else "",
                head="" if lost else str(path),
                detail=f"the package {'lost' if lost else 'gained'} its __init__.py",
            )


def files(moved: Moves, before: Origins, after: Origins) -> Iterator[Finding]:
    """Find files that mean something else to the import system than before.

    Args:
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        A new top-level package, a module docstring that is gone, a source encoding that
        differs, and a package that gained or lost its ``__init__.py`` around its modules.
    """
    tops = {name.partition(".")[0] for name in before.modules}
    for old, new in counterparts(moved, before, after):
        name = new.name
        if old is None and name not in tops and "." not in name:
            detail = "a new top-level package, which can shadow an installed one"
            yield Finding.within(Kind.APPEARED, name, old, new, detail)
        if old is None:
            continue
        if before.table(old.name).documented and not after.table(name).documented:
            detail = "the module docstring is gone"
            yield Finding.within(Kind.VANISHED, f"{name}.__doc__", old, new, detail)
        coding, coding_now = before.table(old.name).coding, after.table(name).coding
        if coding != coding_now:
            detail = f"{coding} -> {coding_now}"
            yield Finding.within(Kind.REBOUND, f"{name} coding", old, new, detail)
    yield from _packages(before, after)
