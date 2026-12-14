"""Pair the statements of two revisions and report everything a move would not do."""

from collections import defaultdict
from collections.abc import Callable, Hashable, Mapping
from difflib import unified_diff
from itertools import starmap
from pathlib import PurePosixPath

from archcheck import parse
from moveproof._bindings import rebindings, translation
from moveproof._effects import is_logger
from moveproof._modules import module_findings, stale_strings
from moveproof._order import disorder
from moveproof._origins import Origins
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
from moveproof.models import Finding, Pairs, Statement, Verdict

type Key = Callable[[Statement], Hashable]


def _match(
    base: list[Statement], head: list[Statement], key: Key
) -> tuple[Pairs, list[Statement], list[Statement]]:
    """Pair statements with equal keys, each at most once.

    Args:
        base: Unpaired statements before the change.
        head: Unpaired statements after it.
        key: What a pair has in common; None never pairs.

    Returns:
        The pairs, then what is left of each side.
    """
    waiting: defaultdict[Hashable, list[Statement]] = defaultdict(list)
    for statement in head:
        waiting[key(statement)].append(statement)
    pairs: Pairs = []
    rest = []
    for statement in base:
        found = key(statement)
        if found is not None and waiting[found]:
            pairs.append((statement, waiting[found].pop(0)))
        else:
            rest.append(statement)
    return pairs, rest, [statement for group in waiting.values() for statement in group]


def pair(
    base: list[Statement], head: list[Statement]
) -> tuple[Pairs, Pairs, list[Statement], list[Statement]]:
    """Give every statement at most one counterpart.

    A statement that stayed in its module is paired there before one elsewhere, so a copy never
    takes the place of the original. A changed statement is paired by name alone.

    Args:
        base: Statements of the changed modules before the change.
        head: Statements of the changed modules after it.

    Returns:
        Identical pairs, changed pairs, then the unpaired base and head statements.
    """
    same, base, head = _match(base, head, lambda s: (s.name, s.tree, s.path))
    moved, base, head = _match(base, head, lambda s: (s.name, s.tree))
    edited, base, head = _match(base, head, lambda s: (s.name, s.path) if s.name else None)
    rewritten, base, head = _match(base, head, lambda s: s.name or None)
    return same + moved, edited + rewritten, base, head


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
        Changed statements with their diffs, then the unpaired ones.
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
    found += [_finding(VANISHED, was, None) for was in vanished]
    return found + [
        _finding(DUPLICATED if (now.name, now.tree) in known else APPEARED, None, now)
        for now in appeared
    ]


def prove(base: Mapping[str, str], head: Mapping[str, str]) -> Verdict:
    """Compare two source trees statement by statement.

    A move leaves each top-level statement's syntax tree intact, positions aside, keeps as
    many copies of it as there were and keeps the order of statements that run on import.
    Every statement of every module, changed or not, must still read the same definitions,
    and every module must still offer the same names. What cannot be followed is reported.
    A new module may create its own logger.

    Args:
        base: Source by repository path before the change.
        head: Source by repository path after it.

    Returns:
        The moves found and everything a move would not do.
    """
    differs = {path for path in base.keys() | head.keys() if base.get(path) != head.get(path)}
    old_modules = [parse(PurePosixPath(path), source) for path, source in sorted(base.items())]
    new_modules = [
        module
        for module in old_modules
        if str(module.path) in head.keys() - differs  # parsed once, so scanned once
    ] + [parse(PurePosixPath(path), head[path]) for path in sorted(differs & head.keys())]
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
    appeared = [
        now
        for now in appeared
        if now.module in before.modules or not is_logger(now.module, now.nodes[0], after)
    ]
    discrepancies = _paired(same, edited, vanished, appeared)
    discrepancies += list(starmap(_finding, disorder(same, moved, before, after)))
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
