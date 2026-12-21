"""Serve a chunk from its version's active manifest, or say why it cannot be served."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.dtos import ChunkOut, ReadChunkQuery
from exactdocs.retrieval.errors import ChunkNotFoundError, MovedSection, StaleChunkError
from exactdocs.retrieval.models import Access, ChunkId, DocTarget, ManifestStatus, SearchableVersion
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    ActiveManifests,
    ArticleSuggestions,
    ChunkRepository,
    RenamedPaths,
    SearchableVersions,
)
from exactdocs.retrieval.use_cases._searching._sections import pick


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadChunkUseCase:
    """Implements ``ports.driving.ReadChunk``."""

    versions: SearchableVersions
    """Resolves the chunk's version to its active manifest."""
    manifests: ActiveManifests
    """What the catalog says about the manifests that hold the chunk."""
    chunks: ChunkRepository
    """Reads the chunk and the manifests that hold it."""
    renames: RenamedPaths | None = None
    """Where a stale chunk's article went; without it only the old path is tried."""
    suggestions: ArticleSuggestions | None = None
    """The version's paths closest to a stale chunk's article when that is gone; none without it."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ReadChunkQuery) -> ChunkOut:
        """Serve the chunk from its version's active manifest, or say why it cannot be served.

        Args:
            query: The chunk ID.

        Returns:
            The chunk.

        Raises:
            StaleChunkError: The ID is of a superseded manifest of a version that still exists.
            ChunkNotFoundError: No version serves the ID (unknown, still pending, or collected).
        """
        chunk_id = ChunkId(query.chunk_id)
        holders = await self.chunks.manifests_with_chunk(chunk_id)
        # The ID is a hash of the version it was issued for, so all holders share one version_id.
        # Anything else is not a state we understand: refuse rather than guess from the first row.
        if len({m.version_id for m in holders}) != 1:
            raise ChunkNotFoundError(query.chunk_id)
        first = holders[0]
        if not await self.access.allows(first.library, Access.READ):
            raise ChunkNotFoundError(query.chunk_id)
        ref = first.version_id.removeprefix(f"{first.library}/")
        version = await self.versions.find(first.library, ref)
        ids = {m.manifest_id for m in holders}
        if version is not None and version.manifest_id in ids:
            stored = await self.chunks.get(version.manifest_id, chunk_id)
            if (
                stored is not None
                and stored.version_id == f"{version.library.lower()}/{version.version}"
            ):
                return ChunkOut.from_stored(version, stored)
        # Note: manifests the catalog already collected (E9-03) are unknown to it, so after
        # collection an old ID reports not_found, not stale, until tombstones keep them (E9-03).
        # Those must keep the old path, headings, occurrence and content hash too, or the new
        # location (E7-09) is lost with the manifest.
        statuses = await self.manifests.statuses(ids)
        superseded = [i for i, s in statuses.items() if s is ManifestStatus.SUPERSEDED]
        if superseded:
            # Any superseded holder gives the same old chunk (the ID hashes its content); the
            # smallest ID keeps the choice deterministic.
            moved = await self._moved(version, ChunkId(query.chunk_id), min(superseded))
            close = (
                await self._closest(version, ChunkId(query.chunk_id), min(superseded))
                if moved is None
                else ()
            )
            raise StaleChunkError(query.chunk_id, first.library, ref, moved, close)
        raise ChunkNotFoundError(query.chunk_id)  # only pending manifests hold it: not served yet

    async def _closest(
        self, version: SearchableVersion | None, chunk_id: ChunkId, old_manifest: str
    ) -> Sequence[str]:
        """Name the version's paths closest to a stale chunk's article, which it no longer has.

        Args:
            version: The version now, with its active manifest; ``None`` when it has none.
            chunk_id: The stale chunk ID.
            old_manifest: The manifest that held the chunk.

        Returns:
            The closest paths, best first; none when nothing is known.
        """
        if version is None or self.suggestions is None:
            return ()
        old = await self.chunks.get(old_manifest, chunk_id)
        if old is None:
            return ()
        target = DocTarget(library=version.library, version=version.version)
        return await self.suggestions.close_to(target, old.row.article_path)

    async def _moved(
        self, version: SearchableVersion | None, chunk_id: ChunkId, old_manifest: str
    ) -> MovedSection | None:
        """Find the stale chunk's section in the active manifest: two reads, one rename lookup.

        The article is the old path, or where the rename map put it. The rename map covers one hop
        (the active manifest against the version before it), so an ID several re-syncs old whose
        article moved earlier gets no location. The section is then picked by ``pick``.

        Args:
            version: The version now, with its active manifest; ``None`` when it has none.
            chunk_id: The stale chunk ID.
            old_manifest: The manifest that held the chunk.

        Returns:
            Where the section is now, or ``None`` when not even the article is found.
        """
        old = await self.chunks.get(old_manifest, chunk_id)
        if version is None or old is None:
            return None
        path = old.row.article_path
        current = await self.chunks.article(version.manifest_id, path)
        if not current and self.renames is not None:
            target = DocTarget(library=version.library, version=version.version)
            # No rename known: keep the old path. Its article is empty, so the result is no
            # location rather than a guess.
            path = await self.renames.new_path(target, path) or path
            current = await self.chunks.article(version.manifest_id, path)
        if not current:
            return None  # the article is gone
        match = pick(current, old.chunk, old.row.position)
        if match is None:
            return MovedSection(article_path=path)
        return MovedSection(
            article_path=path,
            chunk_id=match.chunk_id,
            heading_path=match.heading_path,
            anchor=match.anchor,
            text_changed=match.content_hash != old.chunk.content_hash,
        )
