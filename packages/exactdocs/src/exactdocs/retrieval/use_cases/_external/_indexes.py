"""Keep the external search and vector backends in step with the stored chunks (#352)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from functools import partial

from exactdocs.retrieval.constants._external import (
    EXTERNAL_PAGE,
    EXTERNAL_WRITE_ATTEMPTS,
    EXTERNAL_WRITE_RETRY_SECONDS,
)
from exactdocs.retrieval.errors import (
    IndexBackendUnavailableError,
    RetiredEmbeddingSpaceError,
    UnknownEmbeddingSpaceError,
)
from exactdocs.retrieval.models import (
    ChunkId,
    ChunkKey,
    EmbeddingSpace,
    EmbeddingSpaceId,
    IndexedManifest,
    IndexKind,
    SpaceState,
    StoredChunk,
)
from exactdocs.retrieval.ports.driven import (
    ChunkRepository,
    IndexBackend,
    SearchBackend,
    StoredVectors,
    VectorBackend,
    VectorIndex,
)
from exactdocs.retrieval.use_cases._index_rows import index_entry

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalIndexes:
    """Keeps the external search and vector backends in step with the stored chunks (#352).

    The database is the source of truth: a backend holds a derived copy, one entry per chunk row
    of each version (version isolation), written from the database and rebuilt from it. A write
    the backend does not take is tried ``attempts`` times with doubling waits, inside the job
    step that made it; then ``IndexBackendUnavailableError`` fails that job (an import, an
    embedding batch, a removal or collection, a re-tag), whose retry writes it again, and the
    drift check names whatever is still missing. Writes come before the database's own change
    where losing them would go unnoticed: a removal deletes from the backends first, a vector
    reaches the backend before the store takes it (else the embed job would find it done).
    """

    chunks: ChunkRepository
    """The stored chunks: what every entry is made from."""
    search: SearchBackend | None = None
    """The external search backend; ``None``: search lives in the database."""
    vectors: VectorBackend | None = None
    """The external vector backend; ``None``: vectors live in the database alone."""
    store: VectorIndex | None = None
    """The database's vector store: its spaces and coverage (needed with ``vectors``)."""
    stored: StoredVectors | None = None
    """Reads the store's vectors back, for a version's copy (needed with ``vectors``)."""
    attempts: int = EXTERNAL_WRITE_ATTEMPTS
    """Tries of one write while the backend does not answer."""
    retry_seconds: float = EXTERNAL_WRITE_RETRY_SECONDS
    """The first wait between tries; it doubles each time."""
    page_size: int = EXTERNAL_PAGE
    """Chunks read and written per call."""
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    """Waits between tries (tests: no wait)."""

    @property
    def kinds(self) -> tuple[IndexKind, ...]:
        """The external indexes configured, search first."""
        configured = ((IndexKind.SEARCH, self.search), (IndexKind.VECTORS, self.vectors))
        return tuple(kind for kind, backend in configured if backend is not None)

    async def write(self, backend: IndexBackend, call: Callable[[], Awaitable[None]]) -> None:
        """Make one write, trying again with a growing wait while the backend does not answer.

        The last try's ``IndexBackendUnavailableError`` is the caller's: it fails the job.

        Args:
            backend: The backend written to (named in the log).
            call: Makes the write.
        """
        for attempt in range(self.attempts - 1):
            try:
                await call()
            except IndexBackendUnavailableError as error:
                logger.warning(
                    "the index backend %r did not take a write (try %d of %d): %s",
                    backend.name,
                    attempt + 1,
                    self.attempts,
                    error.reason,
                )
                await self.sleep(self.retry_seconds * 2**attempt)
            else:
                return
        await call()

    async def live_spaces(self) -> list[EmbeddingSpace]:
        """List the embedding spaces whose vectors the vector backend holds a copy of.

        Returns:
            Every space that is not retired; none without an external vector backend.
        """
        if self.vectors is None or self.store is None:
            return []
        return [s for s in await self.store.spaces() if s.state is not SpaceState.RETIRED]

    async def put_version(
        self, manifest: IndexedManifest, paths: Collection[str] | None = None
    ) -> tuple[int, int]:
        """Write a version's chunks, and their stored vectors in every space in use, page by page.

        Adds or replaces entries, so it is safe to repeat (a replayed import, a rebuild).

        Args:
            manifest: The version.
            paths: Only the chunks of these articles; every chunk when ``None``.

        Returns:
            The entries written to the search backend and to the vector backend.
        """
        if not self.kinds:
            return (0, 0)
        spaces = await self.live_spaces()
        search, vectors = 0, 0
        after: ChunkId | None = None
        while read := await self.chunks.page(manifest.manifest_id, after, self.page_size):
            after = read[-1].row.chunk_id
            page = read if paths is None else [c for c in read if c.row.article_path in paths]
            if page and self.search is not None:
                backend = self.search
                entries = [index_entry(manifest, c) for c in page]
                await self.write(backend, partial(backend.put, manifest, entries))
                search += len(entries)
            for space in spaces if page else ():
                vectors += await self._put_vectors(space, manifest, page)
            if len(read) < self.page_size:
                break
        return (search, vectors)

    async def _put_vectors(
        self,
        space: EmbeddingSpace,
        manifest: IndexedManifest,
        page: Sequence[StoredChunk],
        vectors: Mapping[ChunkKey, tuple[float, ...]] | None = None,
    ) -> int:
        """Write the entries of these chunks that have a vector in the space.

        Args:
            space: The space.
            manifest: The version.
            page: Some of its chunks.
            vectors: Their vectors; read from the store when not given.

        Returns:
            The entries written.
        """
        backend, store = self.vectors, self.stored
        if backend is None or store is None:
            return 0
        if vectors is None:
            try:
                vectors = await store.stored(space.id, {self._key(c) for c in page})
            except UnknownEmbeddingSpaceError, RetiredEmbeddingSpaceError:
                return 0  # retired meanwhile: its copy is dropped with it
        entries = [
            index_entry(manifest, c, vectors[self._key(c)]) for c in page if self._key(c) in vectors
        ]
        if entries:
            await self.write(backend, partial(backend.put, space, manifest, entries))
        return len(entries)

    async def copy_vectors(
        self, space: EmbeddingSpace, vectors: Mapping[ChunkKey, tuple[float, ...]]
    ) -> None:
        """Copy vectors of stored chunks to every version that holds those chunks.

        Args:
            space: The space they belong to.
            vectors: The checked, float32 vectors, by chunk.
        """
        if self.vectors is None or not vectors:
            return
        for manifest, rows in await self._by_manifest(await self.chunks.holding(list(vectors))):
            await self._put_vectors(space, manifest, rows, vectors)

    async def remove_vectors(self, space_id: EmbeddingSpaceId, keys: Collection[ChunkKey]) -> None:
        """Delete the copies of these chunks' vectors from every version that holds them.

        Args:
            space_id: The space.
            keys: The chunks.
        """
        backend = self.vectors
        if backend is None or not keys:
            return
        grouped: dict[str, list[ChunkId]] = {}
        for stored in await self.chunks.holding(list(keys)):
            grouped.setdefault(stored.manifest_id, []).append(stored.row.chunk_id)
        for manifest_id, chunk_ids in grouped.items():
            await self.write(backend, partial(backend.remove, space_id, manifest_id, chunk_ids))

    async def _by_manifest(
        self, rows: Sequence[StoredChunk]
    ) -> list[tuple[IndexedManifest, list[StoredChunk]]]:
        """Group chunk rows by their manifest.

        Args:
            rows: Rows of any manifests.

        Returns:
            Each manifest still indexed, with its rows.
        """
        grouped: dict[str, list[StoredChunk]] = {}
        for stored in rows:
            grouped.setdefault(stored.manifest_id, []).append(stored)
        found: list[tuple[IndexedManifest, list[StoredChunk]]] = []
        for manifest_id, held in grouped.items():
            manifests = await self.chunks.find_manifests(
                manifest_id=manifest_id, library=None, indexed_before=None
            )
            found += [(m, held) for m in manifests]
        return found

    async def forget(self, manifest_ids: Collection[str]) -> None:
        """Delete these versions from every backend (before the database deletes their chunks).

        Args:
            manifest_ids: The versions.
        """
        doomed = list(dict.fromkeys(manifest_ids))
        if not doomed:
            return
        if (search := self.search) is not None:
            await self.write(search, partial(search.delete, doomed))
        if (vectors := self.vectors) is not None:
            await self.write(vectors, partial(vectors.delete, doomed))

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop a retired space's copy.

        Args:
            space_id: The space.
        """
        if (vectors := self.vectors) is not None:
            await self.write(vectors, partial(vectors.drop_space, space_id))

    async def refresh(self, manifest_id: str, paths: Collection[str]) -> None:
        """Write some articles of a version again, whose tags changed.

        Args:
            manifest_id: The version.
            paths: The articles.
        """
        if not self.kinds:
            return
        for manifest in await self.chunks.find_manifests(
            manifest_id=manifest_id, library=None, indexed_before=None
        ):
            await self.put_version(manifest, paths)

    @staticmethod
    def _key(stored: StoredChunk) -> ChunkKey:
        """Name the stored chunk a manifest row points at (what a vector is keyed by).

        Args:
            stored: The chunk with its row.

        Returns:
            (blob SHA, config hash, position).
        """
        return (stored.row.chunk_set[0], stored.row.chunk_set[1], stored.row.position)
