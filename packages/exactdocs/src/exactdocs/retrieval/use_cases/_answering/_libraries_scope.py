"""The answering agent's reads across the libraries of a question's scope (#428)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._agents import AGENT_SEARCH_LIMIT
from exactdocs.retrieval.models import (
    ArticleEntry,
    ChunkId,
    Outline,
    SearchHit,
    StoredChunk,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import ChunkRepository, SearchIndex
from exactdocs.retrieval.use_cases._answering._version_browser import VersionBrowser


@dataclass(frozen=True, slots=True, kw_only=True)
class LibrariesScope:
    """Implements ``ports.driven.LibrariesBrowser``: the answering agent's reads (#428).

    One ``VersionBrowser`` per library of the question's scope, each pinned to that library's
    default version and the call's tag filter, so every read keeps the rules of an agentic search
    of one version (and records the same trace). A library is named by the model, so it is looked
    up in the scope (any letter case); one outside it reads as not found. ``read`` remembers the
    chunks the agent read, in order: the sources of an answer whose run stopped.
    """

    browsers: Mapping[str, VersionBrowser]
    """A browser per library of the scope, by case-folded library ID, in the order chosen."""
    search: SearchIndex
    """The BM25 index, searched over every library of the scope at once."""
    chunks: ChunkRepository
    """The chunks of the scope's versions."""
    tag_filter: TagFilter = field(default_factory=TagFilter)
    """The call's tag filter."""
    read: list[tuple[str, ChunkId]] = field(default_factory=list)
    """``(library, chunk)`` of every chunk the agent read, in order."""

    def _browser(self, library: str) -> VersionBrowser | None:
        """Find the browser of a library the model named.

        Args:
            library: The library ID as the model wrote it.

        Returns:
            Its browser, or ``None`` when the library is not in the scope.
        """
        return self.browsers.get(library.strip().casefold())

    def spelled(self, library: str) -> str | None:
        """Spell a library the model named as the scope does.

        Args:
            library: The library ID as the model wrote it.

        Returns:
            The scope's spelling, or ``None`` when the library is not in the scope.
        """
        browser = self._browser(library)
        return None if browser is None else browser.version.library

    def libraries(self) -> Sequence[tuple[str, str]]:
        """Name the libraries of the scope.

        Returns:
            ``(library, version)`` of each, in the order chosen.
        """
        return [(b.version.library, b.version.version) for b in self.browsers.values()]

    async def search_docs(
        self, query: str, library: str | None, limit: int
    ) -> Sequence[tuple[str, SearchHit, StoredChunk]]:
        """Search the scope (or one library of it) with BM25, within the tag filter.

        Args:
            query: The words to look for.
            library: One library of the scope; ``None`` for all of them in one ranking.
            limit: How many hits at most (1 to ``AGENT_SEARCH_LIMIT``).

        Returns:
            ``(library, hit, chunk)`` of the best hits, best first; nothing for a blank query or
            a library outside the scope.
        """
        wanted = min(max(limit, 1), AGENT_SEARCH_LIMIT)
        if library is not None:
            browser = self._browser(library)
            if browser is None:
                return ()
            found = await browser.search_docs(query, wanted)
            return [(browser.version.library, hit, chunk) for hit, chunk in found]
        if not query.strip():
            return ()
        by_manifest = {b.version.manifest_id: b for b in self.browsers.values()}
        hits = await self.search.search_many(list(by_manifest), query, self.tag_filter, wanted)
        wanted_chunks: dict[str, list[ChunkId]] = {}
        for found_hit in hits:
            wanted_chunks.setdefault(found_hit.manifest_id, []).append(found_hit.hit.chunk_id)
        stored = await self.chunks.get_across(wanted_chunks)
        found_all = [
            (by_manifest[f.manifest_id], f.hit, stored[f.manifest_id, f.hit.chunk_id])
            for f in hits
            if (f.manifest_id, f.hit.chunk_id) in stored
        ]
        for browser in by_manifest.values():  # each library's explored path and trace
            mine = [c for b, _, c in found_all if b is browser]
            browser.searched(query, mine)
        return [(b.version.library, hit, chunk) for b, hit, chunk in found_all]

    async def list_articles(self, library: str, prefix: str = "") -> Sequence[ArticleEntry]:
        """List a library's articles under a folder.

        Args:
            library: A library of the scope.
            prefix: A folder; empty for every article.

        Returns:
            The articles; none for a library outside the scope.
        """
        browser = self._browser(library)
        return () if browser is None else await browser.list_articles(prefix)

    async def article_outline(self, library: str, path: str) -> Outline | None:
        """Read an article's heading tree.

        Args:
            library: A library of the scope.
            path: The article's path.

        Returns:
            The outline, or ``None`` when the library is outside the scope or has no such article.
        """
        browser = self._browser(library)
        return None if browser is None else await browser.article_outline(path)

    async def read_chunk(self, library: str, chunk_id: str) -> StoredChunk | None:
        """Read one chunk, cut at ``AGENT_CHUNK_CHARS``.

        Args:
            library: A library of the scope.
            chunk_id: Its ID.

        Returns:
            The chunk, or ``None`` when it is not in the scope.
        """
        browser = self._browser(library)
        if browser is None:
            return None
        stored = await browser.read_chunk(chunk_id)
        if stored is not None:
            self.read.append((browser.version.library, stored.row.chunk_id))
        return stored

    async def admit(self, cited: Sequence[tuple[str, str]]) -> Sequence[tuple[str, str]]:
        """Keep the ``(library, chunk ID)`` pairs the scope holds and the tag filter keeps.

        Args:
            cited: The agent's citations, as the model wrote them.

        Returns:
            The admitted pairs, in order, once each, each library as the scope spells it.
        """
        by_library: dict[str, list[str]] = {}
        for library, chunk_id in cited:
            if (browser := self._browser(library)) is not None:
                by_library.setdefault(browser.version.library, []).append(chunk_id)
        admitted: set[tuple[str, str]] = set()
        for library, chunk_ids in by_library.items():
            browser = self.browsers[library.casefold()]
            admitted.update((library, c) for c in await browser.admit(chunk_ids))
        kept: dict[tuple[str, str], None] = {}
        for library, chunk_id in cited:
            if (name := self.spelled(library)) is not None and (name, chunk_id) in admitted:
                kept.setdefault((name, chunk_id))
        return list(kept)
