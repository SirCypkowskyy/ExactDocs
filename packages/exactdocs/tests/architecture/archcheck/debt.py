"""Measure excess per named finding and check it against the previous inventory."""

from collections import Counter
from collections.abc import Iterable
from pathlib import PurePosixPath

from archcheck.constants import DEBT_LIMITS
from archcheck.diagnostic import Violation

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


def render(entries: Entries, transfers: Transfers) -> str:
    """Produce a stable, line-oriented review diff.

    Args:
        entries: Measured excess.
        transfers: Optional original paths, retained only on active findings.

    Returns:
        Sorted tab-separated ledger.
    """
    rows = []
    for key, value in sorted(entries.items()):
        fields = [*key, str(value)]
        if key in transfers:
            fields.append(transfers[key])
        rows.append("\t".join(fields) + "\n")
    return "".join(rows)


def parse_ledger(text: str) -> tuple[Entries, Transfers]:
    """Reject duplicate keys and ambiguous spellings.

    Args:
        text: A committed inventory.

    Returns:
        Recorded excess and transfer sources.

    Raises:
        ValueError: A row is invalid or repeated.
    """
    entries: Entries = {}
    transfers: Transfers = {}
    for row in text.split("\n")[:-1]:
        path, rule, symbol, amount, *origin = row.split("\t")
        key = path, rule, symbol
        if key in entries:
            message = f"duplicate debt entry {key}"
            raise ValueError(message)
        entries[key] = int(amount)
        if entries[key] <= 0 or not all(key):
            message = f"invalid debt entry {key}"
            raise ValueError(message)
        if origin:
            (transfers[key],) = origin
    if text != render(entries, transfers):
        message = "Expected sorted debt rows with LF line endings"
        raise ValueError(message)
    return entries, transfers


def check_snapshot(actual: Entries, recorded: Entries) -> None:
    """Require the checked-in allowances to equal the current diagnostics.

    Args:
        actual: Measurements in the checkout.
        recorded: Committed allowances.

    Raises:
        ValueError: An allowance was left behind or a diagnostic is missing.
    """
    for key, value in recorded.items():
        if actual.get(key, 0) < value:
            message = f"stale debt {key}: recorded {value}, measured {actual.get(key, 0)}"
            raise ValueError(message)
    for key, value in actual.items():
        if value > recorded.get(key, 0):
            message = f"unrecorded debt {key}: measured {value}, recorded {recorded.get(key, 0)}"
            raise ValueError(message)


def check_changes(
    before: Entries,
    previous: Transfers,
    after: Entries,
    transfers: Transfers,
    existing: set[str],
) -> None:
    """Allow a smaller residual to move once into a new leaf of its own package.

    Args:
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        after: Current measurements.
        transfers: Origins declared in the change.
        existing: Paths present in the base tree.

    Raises:
        ValueError: A finding grew, appeared or claimed an invalid transfer.
    """
    retired: set[Key] = set()
    for key, value in after.items():
        if key in before:
            if value > before[key]:
                message = f"debt grew {key}: {before[key]} -> {value}"
                raise ValueError(message)
            if key in transfers and transfers[key] != previous.get(key):
                message = f"unexpected transfer on existing debt {key}"
                raise ValueError(message)
            continue
        if key not in transfers:
            message = f"new debt {key}: {value}"
            raise ValueError(message)
        path, rule, symbol = key
        source = transfers[key]
        old = source, rule, symbol
        if (
            old in after
            or old in retired
            or before.get(old, 0) <= value
            or path in existing
            or not PurePosixPath(path).is_relative_to(PurePosixPath(source).with_suffix(""))
        ):
            message = f"invalid transfer {old} -> {key}: retire one larger finding in the split"
            raise ValueError(message)
        retired.add(old)
