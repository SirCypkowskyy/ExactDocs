"""Why ``pg_search`` cannot answer in a database."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Bm25Missing:
    """Why `pg_search` cannot answer in this database."""

    reason: str
    """A sentence for the operator's log."""
    misconfigured: bool
    """The server could do it (the extension is available, or a writing process could build the
    index): probably a mistake, worth a warning. ``False``: the server has no `pg_search`."""
