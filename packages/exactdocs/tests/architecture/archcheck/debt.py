"""Measure excess per named finding and check it against the previous inventory."""

from collections import Counter
from collections.abc import Iterable
from collections.abc import Set as AbstractSet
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


def delta(before: Entries, previous: Transfers, after: Entries, transfers: Transfers) -> list[str]:
    """List every row that differs between two inventories, whatever file holds it.

    Args:
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        after: Current measurements.
        transfers: Origins declared in the change.

    Returns:
        Each changed finding in ledger order, its base row marked ``-`` and its current row ``+``.
    """
    old = dict(zip(sorted(before), render(before, previous).splitlines(), strict=True))
    new = dict(zip(sorted(after), render(after, transfers).splitlines(), strict=True))
    return [
        sign + rows[key]
        for key in sorted(old.keys() | new.keys())
        if old.get(key) != new.get(key)
        for sign, rows in (("-", old), ("+", new))
        if key in rows
    ]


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
    removed: AbstractSet[str] = frozenset(),
) -> None:
    """Move a named finding once. Numeric excess must fall and occurrence counts cannot grow.

    Args:
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        after: Current measurements.
        transfers: Origins declared in the change.
        existing: Paths present in the base tree.
        removed: Base paths the change deleted. Their findings may move whole to a new file.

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
            old = _moved_import(key, before, after, removed)
            if old is None or old in retired or value > before[old]:
                message = f"new debt {key}: {value}"
                raise ValueError(message)
            retired.add(old)
            continue
        _, rule, symbol = key
        old = transfers[key], rule, symbol
        if old in retired:
            message = f"invalid transfer {old} -> {key}: another destination claimed this source"
            raise ValueError(message)
        _check_move(old, key, before, after, existing, relocated=old[0] in removed)
        retired.add(old)


def _moved_import(
    key: Key, before: Entries, after: Entries, removed: AbstractSet[str]
) -> Key | None:
    """The base finding a private import renames when the change moved the imported module whole.

    The importer keeps its path, so no transfer column can name the source: the symbol's
    module path changes instead (``a._x`` becomes ``pkg.a._x``).

    Args:
        key: A finding absent from the base.
        before: Trusted base measurements.
        after: Current measurements.
        removed: Base paths the change deleted.

    Returns:
        The retired base finding, or ``None`` when ``key`` is new debt.
    """
    path, rule, symbol = key
    if rule != "private-symbol":
        return None
    name = symbol.rpartition(".")[2]
    for old in before:
        module, _, old_name = old[2].rpartition(".")
        stem = module.replace(".", "/")
        gone = any(item.endswith((f"/{stem}.py", f"/{stem}/__init__.py")) for item in removed)
        if old[:2] == (path, rule) and old_name == name and old not in after and gone:
            return old
    return None


def _check_move(
    old: Key, key: Key, before: Entries, after: Entries, existing: set[str], *, relocated: bool
) -> None:
    """Check that the new finding can consume the retired one.

    A split moves part of a module into a new leaf of its own package and must shrink a
    numeric excess. A relocation moves a deleted module whole to a new path anywhere, so its
    findings keep their value but cannot grow.

    Args:
        old: The declared source with the same rule and symbol.
        key: The new finding.
        before: Trusted base measurements.
        after: Current measurements.
        existing: Base tree paths.
        relocated: The change deleted the source module.

    Raises:
        ValueError: The move creates debt or leaves the split package.
    """
    path, rule, _ = key
    if old not in before:
        reason = "no source with this rule and symbol"
    elif old in after:
        reason = "source finding still present"
    elif after[key] > before[old]:
        reason = f"excess grew from {before[old]} to {after[key]}"
    elif rule in DEBT_LIMITS and after[key] == before[old] and not relocated:
        reason = "numeric excess must shrink"
    elif path in existing:
        reason = "destination already existed"
    elif not relocated and not PurePosixPath(path).is_relative_to(
        PurePosixPath(old[0]).with_suffix("")
    ):
        reason = "outside the split package"
    else:
        return
    message = f"invalid transfer {old} -> {key}: {reason}"
    raise ValueError(message)
