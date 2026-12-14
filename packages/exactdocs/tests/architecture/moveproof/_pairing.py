"""Pair the statements of two revisions one to one."""

from collections import defaultdict
from collections.abc import Callable, Hashable, Iterator

from moveproof.constants import UNNAMED
from moveproof.models import Statement

type Pairs = list[tuple[Statement, Statement]]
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


def reordered(same: Pairs) -> Iterator[tuple[Statement, Statement, str]]:
    """Find statements that no longer run in the order they had.

    Statements that share both their old and their new module keep their relative order, and
    the top-level imports that run after a statement stay the same.

    Args:
        same: Pairs with identical trees from the changed modules.

    Yields:
        Both sides of a pair and what now runs in another order.
    """
    latest: dict[tuple[str, str], Statement] = {}
    for old, new in sorted(same, key=lambda pair: (pair[1].path, pair[1].position)):
        ahead = latest.get((old.path, new.path))
        if ahead and old.position < ahead.position:
            label = ahead.name or UNNAMED
            yield old, new, f"now runs after {label} ({ahead.text.splitlines()[0]})"
        else:
            latest[old.path, new.path] = old
        if old.later_imports != new.later_imports:
            yield old, new, "the imports that run after it changed"
