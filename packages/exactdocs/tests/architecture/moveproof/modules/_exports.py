"""Compare the export list of each module."""

import ast
from collections.abc import Iterator

from archcheck import Module
from archcheck._statements import assignments
from moveproof._bindings import counterparts
from moveproof._origins import Origins
from moveproof.constants import COMPUTED, EXPORTS
from moveproof.kinds import Kind
from moveproof.models import Finding, Moves


def exported(module: Module) -> frozenset[str] | None:
    """Read a module's export list without running it.

    Args:
        module: A parsed module.

    Returns:
        The exported names, nothing without a list, or a marker for a list that is built,
        extended or assigned more than once.
    """
    mentions = [n for n in ast.walk(module.tree) if isinstance(n, ast.Name) and n.id == EXPORTS]
    if not mentions:
        return None
    lists = [
        value
        for node in module.tree.body
        for name, value in assignments(node)
        if name == EXPORTS and isinstance(value, (ast.List, ast.Tuple))
    ]
    names = module.exports
    literal = len(mentions) == len(lists) == 1 and names is not None
    return frozenset(names) if literal and len(names) == len(lists[0].elts) else COMPUTED


def _change(old: Module | None, new: Module) -> str:
    """Describe how a module's export list differs.

    Args:
        old: The module at the base, if it existed.
        new: The module at the head.

    Returns:
        What changed, or an empty string for the same set of names.
    """
    was, now = exported(old) if old else None, exported(new)
    if COMPUTED in {was, now}:
        return "not a literal list of names"
    if old is None or was == now:
        return ""
    if was is None or now is None:
        return "the list is new" if was is None else "the list is gone"
    parts = [("dropped", sorted(was - now)), ("added", sorted(now - was))]
    return "; ".join(f"{verb} {', '.join(found)}" for verb, found in parts if found)


def export_lists(moved: Moves, before: Origins, after: Origins) -> Iterator[Finding]:
    """Find modules that export other names than before.

    Args:
        moved: What moved, and where it is now.
        before: Origins of the base revision.
        after: Origins of the head revision.

    Yields:
        One finding per module whose list differs, is new or gone, or cannot be read.
    """
    for old, new in counterparts(moved, before, after):
        if (old is None or old.source != new.source) and (detail := _change(old, new)):
            yield Finding.within(Kind.EXPORTED, f"{new.name}.{EXPORTS}", old, new, detail)
