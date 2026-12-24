"""The search backend: terms counted in dictionaries."""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven.memory_index._rows import (
    Entries,
    held_versions,
    term_score,
)
from exactdocs.retrieval.constants._external import MEMORY_BACKEND
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendHit,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- tests switch it off
class InMemorySearchBackend:
    """Implements ``ports.driven.SearchBackend`` with dictionaries; scores count terms."""

    name: str = MEMORY_BACKEND
    """The registered name."""
    entries: Entries = field(default_factory=dict)
    """Every entry, by manifest then chunk ID."""
    unavailable: bool = False
    """Set it True to stand for a backend that does not answer."""

    async def open(self) -> None:
        """Check the backend answers (``IndexBackendUnavailableError`` when ``unavailable``)."""
        self._answer()

    async def close(self) -> None:
        """Nothing to release."""

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries.

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        self._answer()
        held = self.entries.setdefault(manifest.manifest_id, {})
        held.update({e.chunk_id: e for e in entries})

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries.

        Args:
            manifest_ids: The versions.
        """
        self._answer()
        for manifest_id in manifest_ids:
            self.entries.pop(manifest_id, None)

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """List the versions held.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        self._answer()
        return held_versions(self.entries, library)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries by term counts, headings ten times the body.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        return self._ranked(manifest_ids, query, tag_filter)[:limit]

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the matching entries of each version.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many entries match, by manifest ID; zeros left out.
        """
        return Counter(h.manifest_id for h in self._ranked(manifest_ids, query, tag_filter))

    def _ranked(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> list[BackendHit]:
        """Score every entry of the versions that passes the filter.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            Every match, best first.
        """
        self._answer()
        hits = [
            BackendHit(manifest_id=m, chunk_id=e.chunk_id, score=float(score))
            for m in dict.fromkeys(manifest_ids)
            for e in self.entries.get(m, {}).values()
            if tag_filter.keeps(e.tags) and (score := term_score(e, query.terms))
        ]
        hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
        return hits

    def _answer(self) -> None:
        """Fail as an unreachable backend does.

        Raises:
            IndexBackendUnavailableError: ``unavailable`` is set.
        """
        if self.unavailable:
            raise IndexBackendUnavailableError(self.name, "switched off")
