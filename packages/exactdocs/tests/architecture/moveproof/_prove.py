"""Decide whether a change only moved top-level statements between modules."""

from collections.abc import Mapping
from difflib import unified_diff
from pathlib import PurePosixPath

from archcheck import parse
from moveproof._bindings import rebindings, translation
from moveproof._modules import module_findings
from moveproof._origins import Origins
from moveproof._pairing import Pairs, pair, reordered
from moveproof._statements import statements
from moveproof._strings import stale_strings
from moveproof.constants import (
    APPEARED,
    CHANGED,
    DUPLICATED,
    MOVED,
    REBOUND,
    REORDERED,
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


def _paired(
    same: Pairs, edited: Pairs, vanished: list[Statement], appeared: list[Statement]
) -> list[Finding]:
    """Report what pairing alone shows.

    Args:
        same: Pairs with identical trees.
        edited: Pairs with the same name and different trees.
        vanished: Base statements without a counterpart.
        appeared: Head statements without a counterpart.

    Returns:
        Changed statements with their diffs, reordered ones, then the unpaired ones.
    """
    known = {(statement.name, statement.tree) for statement, _ in same}
    found = [
        _finding(
            CHANGED,
            was,
            now,
            "\n".join(
                unified_diff(
                    was.text.splitlines(), now.text.splitlines(), was.where, now.where, lineterm=""
                )
            ),
        )
        for was, now in edited
    ]
    found += [_finding(REORDERED, *moved) for moved in reordered(same)]
    found += [_finding(VANISHED, was, None) for was in vanished]
    return found + [
        _finding(DUPLICATED if (now.name, now.tree) in known else APPEARED, None, now)
        for now in appeared
    ]


def prove(base: Mapping[str, str], head: Mapping[str, str]) -> Verdict:
    """Compare two source trees statement by statement.

    A pure move leaves each top-level statement's syntax tree intact, positions aside, keeps
    as many copies of it as there were and keeps the order of statements that stay together.
    Every statement of every module, changed or not, must still read the same definitions,
    and every module must still offer the same names. What cannot be followed is reported.

    Args:
        base: Source by repository path before the change.
        head: Source by repository path after it.

    Returns:
        The moves found and everything that is not one.
    """
    differs = {path for path in base.keys() | head.keys() if base.get(path) != head.get(path)}
    old_modules, new_modules = (
        [parse(PurePosixPath(path), source) for path, source in sorted(side.items())]
        for side in (base, head)
    )
    changed = {
        module.name: list(statements(module))
        for module in old_modules
        if str(module.path) in differs
    }
    kept = [
        (statement, statement)
        for module in old_modules
        if str(module.path) not in differs
        for statement in statements(module)
    ]
    old = [statement for found in changed.values() for statement in found]
    new = [s for module in new_modules if str(module.path) in differs for s in statements(module)]
    same, edited, vanished, appeared = pair(old, new)
    before, after = Origins(old_modules), Origins(new_modules)
    moved = translation(same + edited)
    discrepancies = _paired(same, edited, vanished, appeared)
    discrepancies += [
        _finding(REBOUND, *found) for found in rebindings(same + kept, moved, before, after)
    ]
    discrepancies += module_findings(changed, moved, before, after)
    discrepancies += stale_strings(same + edited, before, after)
    return Verdict(
        compared=len(same),
        moved=tuple(_finding(MOVED, was, now) for was, now in same if was.path != now.path),
        discrepancies=tuple(discrepancies),
    )
