"""The entries as the dictionaries hold them: how one scores and what a version adds up to."""

from collections import Counter
from collections.abc import Collection

from exactdocs.retrieval.models import (
    ChunkId,
    HeldVersion,
    IndexEntry,
    identifier_tokens,
)

type Entries = dict[str, dict[ChunkId, IndexEntry]]


def term_score(entry: IndexEntry, terms: Collection[str]) -> int:
    """Score an entry as the in-memory reference index does: heading matches count ten times.

    Args:
        entry: The entry.
        terms: The query's terms.

    Returns:
        The score; 0 when no term matches.
    """
    heading = Counter(identifier_tokens(" ".join(entry.heading_path)).split())
    body = Counter(identifier_tokens(entry.content).split())
    return sum(10 * heading[t] + body[t] for t in terms)


def held_versions(entries: Entries, library: str | None) -> list[HeldVersion]:
    """List the versions held, with their entry counts.

    Args:
        entries: The entries, by manifest then chunk.
        library: Only this library's, if given.

    Returns:
        One per version held.
    """
    return [
        HeldVersion(manifest_id=m, library=next(iter(held.values())).library, entries=len(held))
        for m, held in sorted(entries.items())
        if held and (library is None or next(iter(held.values())).library == library)
    ]
