"""Ledger row types and tab-separated output for snapshots and diffs."""

type Key = tuple[str, str, str]
type Entries = dict[Key, int]
type Transfers = dict[Key, str]


def render_row(key: Key, value: int, transfers: Transfers) -> str:
    """Write one ledger line, with its transfer source when it has one.

    Args:
        key: Source path, rule and offending symbol.
        value: Measured excess.
        transfers: Optional original paths.

    Returns:
        The tab-separated row, ending in LF.
    """
    origin = (transfers[key],) if key in transfers else ()
    return "\t".join((*key, str(value), *origin)) + "\n"
