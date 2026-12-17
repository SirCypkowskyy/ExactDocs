"""Define the ledger key, entry and transfer types and measure debt at head and at the base."""

from collections import Counter
from collections.abc import Iterable

from archcheck.constants import DEBT_LIMITS
from archcheck.source import Violation

type Key = tuple[str, str, str]
type Entries = dict[Key, int]
type Transfers = dict[Key, str]


def measure(findings: Iterable[Violation]) -> Entries:
    """Ignore diagnostic locations and count repeated offenders.

    Args:
        findings: Both source inventories, excluding advisory signals.

    Returns:
        Excess by source path, rule and offending symbol.
    """
    totals: Counter[Key] = Counter()
    for item in findings:
        totals[item.path, item.rule, item.symbol] += item.value - DEBT_LIMITS.get(item.rule, 0)
    return dict(totals)
