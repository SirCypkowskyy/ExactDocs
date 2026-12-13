"""Split the debt ledger into one file per owner and read it back as one inventory."""

from collections.abc import Mapping

from archcheck.constants import DEBT_OWNERS
from archcheck.debt import Entries, Transfers, parse_ledger, render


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
