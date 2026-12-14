"""Compare the names each module offers to the rest of the tree."""

from collections.abc import Iterator

from archcheck import Module
from moveproof._bindings import counterparts, translate
from moveproof._origins import Origins
from moveproof.constants import EXPORTS, MODULE_HOOKS, MODULE_NAMES, UNBOUND
from moveproof.kinds import Kind
from moveproof.models import Finding, Moves, Origin
from moveproof.modules._exports import exported


def _rebound(
    old: Module | None, new: Module, moved: Moves, before: Origins, after: Origins
) -> Iterator[Finding]:
    """Compare where each name of one module leads.

    Args:
        old: The module at the base, if it existed.
        new: The module at the head.
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per name the module binds or exports that leads somewhere else than
        before, or somewhere the proof cannot follow.
    """
    names = after.table(new.name).names
    earlier = before.table(old.name).names if old else {}
    for bound in sorted((names.keys() | (exported(new) or frozenset())) - MODULE_NAMES - {EXPORTS}):
        led = translate(moved, before.of(old.name, bound)) if old and bound in earlier else None
        leads = after.of(new.name, bound) if bound in names else None
        followed = all(origin.followed for origin in (led, leads) if origin)
        if (led is not None and led != leads) or not followed:
            detail = f"{led or UNBOUND} -> {leads or UNBOUND}"
            yield Finding.within(Kind.REBOUND, f"{new.name}.{bound}", old, new, detail)


def _hooks(old: Module, new: Module, before: Origins, after: Origins) -> Iterator[Finding]:
    """Compare the functions a module defines to answer for names it does not bind.

    Args:
        old: The module at the base.
        new: The module at the head.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per ``__getattr__`` or ``__dir__`` the module gained or lost.
    """
    names = after.table(new.name).names
    for hook in sorted(MODULE_HOOKS & (before.table(old.name).names.keys() ^ names.keys())):
        kind = Kind.APPEARED if hook in names else Kind.VANISHED
        detail = f"the module {'now defines' if hook in names else 'no longer defines'} it"
        yield Finding.within(kind, f"{new.name}.{hook}", old, new, detail)


def _shadowed(name: str, before: Origins, after: Origins) -> str:
    """Check a new submodule against the names of its package.

    Importing a submodule binds its name in the package, over whatever the package bound
    under that name.

    Args:
        name: Dotted name of a module the base does not have.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Returns:
        What the name led to that this module replaces, or an empty string.
    """
    parent, _, leaf = name.rpartition(".")
    if leaf in after.table(parent).names:
        bound = after.of(parent, leaf)
        own = bound == Origin(kind=bound.kind, path=name)
        return "" if own else f"{parent} binds {leaf} to {bound}, which this module replaces"
    if leaf in before.table(parent).names:
        return f"{parent} bound {leaf} and no longer does, so the name now leads to this module"
    return ""


def namespaces(moved: Moves, before: Origins, after: Origins) -> Iterator[Finding]:
    """Compare every module that exists on both sides, and the names new ones take.

    Args:
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        A name a module now binds to something else or to something the proof cannot
        follow, a ``__getattr__`` or ``__dir__`` a module gained or lost, and a new
        submodule named like something its package bound.
    """
    for old, new in counterparts(moved, before, after):
        yield from _rebound(old, new, moved, before, after)
        if old:
            yield from _hooks(old, new, before, after)
        if new.name not in before.modules and (detail := _shadowed(new.name, before, after)):
            yield Finding.within(Kind.REBOUND, new.name, old, new, detail)
