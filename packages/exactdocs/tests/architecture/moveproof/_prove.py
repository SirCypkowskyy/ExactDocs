"""Pair the statements of two revisions and report everything a move would not do."""

from collections import defaultdict
from collections.abc import Callable, Hashable, Mapping
from difflib import unified_diff
from pathlib import PurePosixPath
from types import MappingProxyType

from archcheck import Module, parse
from moveproof._bindings import rebindings, translation
from moveproof._effects import is_logger
from moveproof._origins import Origins
from moveproof._statements import statements
from moveproof.kinds import Kind
from moveproof.models import Finding, Pairs, Statement, Verdict
from moveproof.modules import (
    Loads,
    dropped_imports,
    export_lists,
    files,
    namespaces,
    stale_strings,
)
from moveproof.order import Readers, disorder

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
    base: list[Statement], head: list[Statement], renames: Mapping[str, str]
) -> tuple[Pairs, Pairs, list[Statement], list[Statement]]:
    """Give every statement at most one counterpart.

    A statement that stayed in its file, or in a file that was renamed, is paired there
    before one elsewhere, so a copy never takes the place of the original and two modules
    with the same statement keep their own. A changed statement is paired by name alone.

    Args:
        base: Statements of the changed modules before the change.
        head: Statements of the changed modules after it.
        renames: Paths of renamed files, each with its new path.

    Returns:
        Identical pairs, changed pairs, then the unpaired base and head statements.
    """
    same, base, head = _match(base, head, lambda s: (s.name, s.tree, renames.get(s.path, s.path)))
    moved, base, head = _match(base, head, lambda s: (s.name, s.tree))
    edited, base, head = _match(
        base, head, lambda s: (s.name, renames.get(s.path, s.path)) if s.name else None
    )
    rewritten, base, head = _match(base, head, lambda s: s.name or None)
    return same + moved, edited + rewritten, base, head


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
        Finding.of(
            Kind.CHANGED,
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
    found += [Finding.of(Kind.VANISHED, was, None) for was in vanished]
    return found + [
        Finding.of(Kind.DUPLICATED if (now.name, now.tree) in known else Kind.APPEARED, None, now)
        for now in appeared
    ]


def _renamed(
    renames: Mapping[str, str], old_modules: list[Module], new_modules: list[Module]
) -> dict[str, str]:
    """Name the modules whose files were renamed.

    Args:
        renames: Paths at the base, each with the path git says the file has at the head.
        old_modules: Modules of the base.
        new_modules: Modules of the head.

    Returns:
        Dotted names at the base with the names the same files have at the head.
    """
    was = {str(module.path): module.name for module in old_modules}
    now = {str(module.path): module.name for module in new_modules}
    return {was[old]: now[new] for old, new in renames.items() if old in was and new in now}


def prove(
    base: Mapping[str, str],
    head: Mapping[str, str],
    renames: Mapping[str, str] = MappingProxyType({}),
) -> Verdict:
    """Compare two source trees statement by statement.

    A move leaves each top-level statement's syntax tree intact, positions aside, keeps as
    many copies of it as there were and keeps the order of statements that run on import.
    Every statement of every module, changed or not, must still read the same definitions,
    and every module must still offer the same names and load the same modules. What cannot
    be followed is reported. A new module may create its own logger.

    Args:
        base: Source by repository path before the change.
        head: Source by repository path after it.
        renames: Paths of renamed files, each with its new path, as git detects them. A
            module renamed this way counts as the same module under its new name.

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
    same, edited, vanished, appeared = pair(old, new, renames)
    before, after = Origins(old_modules), Origins(new_modules)
    moved = translation(same + edited, _renamed(renames, old_modules, new_modules), before, after)
    appeared = [
        now
        for now in appeared
        if now.module in before.modules or not is_logger(now.module, now.nodes[0], after)
    ]
    return Verdict(
        compared=len(same),
        moved=tuple(Finding.of(Kind.MOVED, was, now) for was, now in same if was.path != now.path),
        discrepancies=(
            *_paired(same, edited, vanished, appeared),
            *disorder(same, moved, before, after),
            *Readers(moved, before, after).findings(same),
            *rebindings(same + kept, moved, before, after),
            *files(moved, before, after),
            *export_lists(moved, before, after),
            *namespaces(moved, before, after),
            *Loads(same + edited, moved, before, after).findings(),
            *dropped_imports(changed, before, after),
            *stale_strings(same + edited, before, after),
        ),
    )
