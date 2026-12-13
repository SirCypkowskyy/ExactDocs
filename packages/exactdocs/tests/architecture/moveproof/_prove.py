"""Decide whether a change only moved top-level statements between modules."""

from collections.abc import Mapping
from difflib import unified_diff
from pathlib import PurePosixPath

from archcheck import Module, parse
from moveproof._bindings import rebindings
from moveproof._pairing import pair
from moveproof._statements import statements
from moveproof.constants import (
    APPEARED,
    CHANGED,
    DUPLICATED,
    MOVED,
    REBOUND,
    UNNAMED,
    VANISHED,
)
from moveproof.models import Finding, Statement, Verdict


def _finding(
    kind: str, base: Statement | None, head: Statement | None, detail: str = ""
) -> Finding:
    """Describe one statement in the verdict.

    Args:
        kind: A kind from constants.
        base: The statement before the change.
        head: The statement after it.
        detail: Evidence; the statement's first line below its decorators by default.

    Returns:
        The finding, located on each side that has the statement.
    """
    known = base or head
    assert known
    lines = known.text.splitlines()
    return Finding(
        kind=kind,
        name=known.name or UNNAMED,
        base=base.where if base else "",
        head=head.where if head else "",
        detail=detail or next(line for line in lines if not line.startswith("@")).strip(),
    )


def prove(base: Mapping[str, str], head: Mapping[str, str]) -> Verdict:
    """Compare the top-level statements of every module that differs between two revisions.

    A pure move leaves each statement's syntax tree intact, positions aside, keeps as many
    copies of it as there were, and keeps every module name it reads bound to the same
    origin. Imports, module docstrings and ``__all__`` may change.

    Args:
        base: Source by repository path before the change.
        head: Source by repository path after it.

    Returns:
        The moves found and everything that is not one.
    """
    changed = {path for path in base.keys() | head.keys() if base.get(path) != head.get(path)}
    before, after = (
        [parse(PurePosixPath(path), source) for path, source in sorted(side.items())]
        for side in (base, head)
    )
    same, edited, vanished, appeared = pair(_changed(before, changed), _changed(after, changed))
    known = {(old.name, old.tree) for old, _ in same}
    discrepancies = [
        _finding(
            CHANGED,
            old,
            new,
            "\n".join(
                unified_diff(
                    old.text.splitlines(), new.text.splitlines(), old.where, new.where, lineterm=""
                )
            ),
        )
        for old, new in edited
    ]
    discrepancies += [
        _finding(REBOUND, old, new, detail)
        for old, new, detail in rebindings(same, edited, before, after)
    ]
    discrepancies += [_finding(VANISHED, old, None) for old in vanished]
    discrepancies += [
        _finding(DUPLICATED if (new.name, new.tree) in known else APPEARED, None, new)
        for new in appeared
    ]
    return Verdict(
        compared=len(same),
        moved=tuple(_finding(MOVED, old, new) for old, new in same if old.path != new.path),
        discrepancies=tuple(discrepancies),
    )


def _changed(modules: list[Module], changed: set[str]) -> list[Statement]:
    """Collect the statements a comparison needs.

    Args:
        modules: Every module of one revision.
        changed: Paths whose source differs between the revisions.

    Returns:
        The statements of the changed modules, in path and source order.
    """
    return [s for module in modules if str(module.path) in changed for s in statements(module)]
