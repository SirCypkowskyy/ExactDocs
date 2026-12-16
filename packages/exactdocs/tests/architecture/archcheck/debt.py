"""Measure excess per named finding and check it against the previous inventory.

The ledger is kept as one file per owner and read back as one inventory.
"""

from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from pathlib import PurePosixPath

from archcheck.constants import DEBT_LIMITS, DEBT_OWNERS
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
        old = source(key, transfers[key], before, previous, existing)
        if old in retired:
            message = f"invalid transfer {old} -> {key}: another destination claimed this source"
            raise ValueError(message)
        _check_move(old, key, transfers[key], before, after, existing)
        retired.add(old)


def leftover(path: str, origin: str, existing: Collection[str]) -> bool:
    """Tell whether a module took the place of its origin when a split made that a package.

    ``models/_unsplit.py`` is one for ``models.py`` once ``models.py`` is gone: it sits
    directly in ``models/``. A module deeper in that package, or one whose origin still
    exists or names another package, is not.

    Args:
        path: The module a base row is on.
        origin: That row's fifth field.
        existing: Base tree paths.
    """
    package = PurePosixPath(origin).with_suffix("")
    return origin not in existing and PurePosixPath(path).parent == package


def source(key: Key, origin: str, before: Entries, previous: Transfers, existing: set[str]) -> Key:
    """Find the base row a transfer consumes.

    That is the row at the declared path. When the base has none there and the declared path
    is the origin a split left behind (see ``leftover``), it is the row of the same rule and
    symbol that a leftover module still holds under that origin. A row moved this way keeps
    the original module as its fifth field, so the same field also finds its source in an
    older base that still has the rows on the original module.

    Args:
        key: The new finding.
        origin: Its fifth field.
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        existing: Base tree paths.

    Returns:
        The source key, or the declared one when nothing else matches.

    Raises:
        ValueError: Two leftover rows match, so the source is ambiguous.
    """
    declared = origin, *key[1:]
    if declared in before:
        return declared
    found = [
        held
        for held in before
        if held[1:] == key[1:]
        and previous.get(held) == origin
        and leftover(held[0], origin, existing)
    ]
    if len(found) > 1:
        message = f"invalid transfer {declared} -> {key}: rows on {found} match"
        raise ValueError(message)
    return found[0] if found else declared


def _check_move(
    old: Key, key: Key, origin: str, before: Entries, after: Entries, existing: set[str]
) -> None:
    """Check that the new finding can consume the retired one.

    Args:
        old: The source with the same rule and symbol.
        key: The new finding.
        origin: The new finding's fifth field. The destination must lie in its package.
        before: Trusted base measurements.
        after: Current measurements.
        existing: Base tree paths.

    Raises:
        ValueError: The move creates debt or leaves the split package or its owner's file.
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
    elif owner(path) != owner(old[0]):
        reason = "into another owner's file"
    elif not PurePosixPath(path).is_relative_to(PurePosixPath(origin).with_suffix("")):
        reason = "outside the split package"
    else:
        return
    message = f"invalid transfer {old} -> {key}: {reason}"
    raise ValueError(message)


def owner(path: str) -> str:
    """Name the shard that records findings for a source path.

    Args:
        path: Repository path of a finding or of a transfer source.

    Returns:
        The owner whose source prefix contains the path.

    Raises:
        ValueError: The path lies outside every owned prefix.
    """
    for name, prefix in DEBT_OWNERS.items():
        if path.startswith(prefix):
            return name
    message = f"no debt shard owns {path}"
    raise ValueError(message)


def split(entries: Entries, transfers: Transfers) -> dict[str, str]:
    """Render every shard, including the empty ones.

    Args:
        entries: Measured excess across the workspace.
        transfers: Optional original paths, retained only on active findings.

    Returns:
        Sorted tab-separated text by shard file name.

    Raises:
        ValueError: A finding lies outside every owned prefix.
    """
    shards: dict[str, Entries] = {name: {} for name in DEBT_OWNERS}
    for key, value in entries.items():
        shards[owner(key[0])][key] = value
    return {f"{name}.tsv": render(rows, transfers) for name, rows in shards.items()}


def join(files: Mapping[str, str]) -> tuple[Entries, Transfers]:
    """Read the shards as one inventory.

    Args:
        files: Text of each file in the shard directory, by name relative to it.

    Returns:
        Recorded excess and transfer sources across all owners.

    Raises:
        ValueError: The directory does not hold exactly one valid file per owner.
    """
    expected = {f"{name}.tsv" for name in DEBT_OWNERS}
    for name in sorted(expected - files.keys()):
        message = f"missing debt shard {name}"
        raise ValueError(message)
    for name in sorted(files.keys() - expected):
        message = f"unexpected debt file {name}"
        raise ValueError(message)
    entries: Entries = {}
    transfers: Transfers = {}
    for name in sorted(expected):
        rows, origins = parse_ledger(files[name])
        for key in rows:
            if key in entries:
                message = f"duplicate debt entry {key} in {name}"
                raise ValueError(message)
            if f"{owner(key[0])}.tsv" != name:
                message = f"misplaced debt entry {key[0]} in {name}"
                raise ValueError(message)
        entries |= rows
        transfers |= origins
    return entries, transfers
