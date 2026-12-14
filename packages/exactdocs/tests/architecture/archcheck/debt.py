"""Measure excess per named finding and check it against the previous inventory."""

from collections import Counter
from collections.abc import Collection, Iterable
from pathlib import PurePosixPath

from archcheck.constants import DEBT_LIMITS, DIRECTORY_RULES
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


def compose(steps: Iterable[dict[str, str]], splits: Collection[str]) -> dict[str, str]:
    """Chain the renames of successive changes into one map from the first paths to the last.

    A pair whose new path lies under the old module's package can be a split or the whole
    module moving into its own package, and Git cannot tell which. The change's ledger says:
    when a row names the old path in its fifth field, the pair is a split and ends the chain
    at the old path. Otherwise it is followed like any rename. Neither reading admits debt:
    a followed module cannot grow and gives nothing to other files, and a split must shrink.

    Args:
        steps: New path by old path for each change, oldest first.
        splits: Paths the checked ledger names as the origin of a split.

    Returns:
        Current path by the path each file had before the first change.
    """
    current: dict[str, str] = {}
    for step in steps:
        first = {now: origin for origin, now in current.items()}
        for old, new in step.items():
            leaf = PurePosixPath(new).is_relative_to(PurePosixPath(old).with_suffix(""))
            if not (leaf and old in splits):
                current[first.get(old, old)] = new
    return current


def follow_renames(
    before: Entries, previous: Transfers, renames: dict[str, str]
) -> tuple[Entries, Transfers]:
    """Carry the base ledger over the files Git says the change renamed.

    A finding of a renamed file is then the same finding at its new path, held by the same
    rules as one that never moved: it cannot grow and needs no origin column. Git pairs each
    deleted file with at most one added file by content, so an allowance cannot be claimed
    by an unrelated file or divided among several. A row of ``DIRECTORY_RULES`` stays where
    it is: it describes a directory, and Git pairs ``__init__.py`` files on a docstring.

    Args:
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        renames: New path by old path.

    Returns:
        Both inventories keyed by the paths in the checked tree.
    """
    moved = {
        key: key if key[1] in DIRECTORY_RULES else (renames.get(key[0], key[0]), *key[1:])
        for key in before
    }
    return (
        {moved[key]: value for key, value in before.items()},
        {moved[key]: renames.get(origin, origin) for key, origin in previous.items()},
    )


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
    """Move a named finding once. Numeric excess must fall and occurrence counts cannot grow.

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
        _, rule, symbol = key
        old = transfers[key], rule, symbol
        if old in retired:
            message = f"invalid transfer {old} -> {key}: another destination claimed this source"
            raise ValueError(message)
        _check_move(old, key, before, after, existing)
        retired.add(old)


def _check_move(old: Key, key: Key, before: Entries, after: Entries, existing: set[str]) -> None:
    """Check that the new finding can consume the retired one.

    Args:
        old: The declared source with the same rule and symbol.
        key: The new finding.
        before: Trusted base measurements.
        after: Current measurements.
        existing: Base tree paths.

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
    elif rule in DEBT_LIMITS and after[key] == before[old]:
        reason = "numeric excess must shrink"
    elif path in existing:
        reason = "destination already existed"
    elif not PurePosixPath(path).is_relative_to(PurePosixPath(old[0]).with_suffix("")):
        reason = "outside the split package"
    else:
        return
    message = f"invalid transfer {old} -> {key}: {reason}"
    raise ValueError(message)
