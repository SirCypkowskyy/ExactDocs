"""Measure excess per named finding and check it against the previous inventory.

The ledger is kept as one file per owner and read back as one inventory.
"""

from collections import Counter
from collections.abc import Iterable, Mapping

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
