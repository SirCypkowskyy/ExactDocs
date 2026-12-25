"""The search backend: BM25 from the ``fts`` extension."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.duckdb_index._database import DuckDBFile
from exactdocs.retrieval.adapters.driven.duckdb_index._queries import (
    Connection,
    held_rows,
    in_transaction,
    one_row,
    refresh_fts,
)
from exactdocs.retrieval.adapters.driven.duckdb_index._rows import search_columns
from exactdocs.retrieval.adapters.driven.duckdb_index._schema import prepare_search
from exactdocs.retrieval.constants._embedded._duckdb import (
    _DUCKDB_COUNT,
    _DUCKDB_MARK_STALE,
    _DUCKDB_SEARCH,
    _DUCKDB_SEARCH_DELETE_CHUNKS,
    _DUCKDB_SEARCH_DELETE_MANIFESTS,
    _DUCKDB_SEARCH_INSERT,
    _DUCKDB_TAGS,
    DUCKDB_BACKEND,
)
from exactdocs.retrieval.constants._indexes import IDENTIFIERS_WEIGHT
from exactdocs.retrieval.constants._indexes._sqlite import HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT
from exactdocs.retrieval.models import (
    BackendHit,
    ChunkId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class DuckDBSearchBackend:
    """Implements ``ports.driven.SearchBackend`` on a DuckDB file, ranked by its ``fts`` BM25."""

    file: DuckDBFile
    """The database file."""
    name: str = DUCKDB_BACKEND
    """The registered name."""

    async def open(self) -> None:
        """Open the file, load ``fts`` from its installed file, create the tables it lacks."""
        await self.file.open(prepare_search, fts=True)

    async def close(self) -> None:
        """Close the file."""
        await self.file.close()

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries; the ``fts`` index is rebuilt at the next search.

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        if not entries:
            return
        columns = [search_columns(e) for e in entries]
        chunks = [e.chunk_id for e in entries]
        params = {
            "manifest": manifest.manifest_id,
            "library": manifest.library,
            "version": manifest.version_id,
            "chunks": chunks,
            "articles": [e.article_path for e in entries],
            "headings": [list(e.heading_path) for e in entries],
            "contents": [e.content for e in entries],
            "tags": [list(e.tags) for e in entries],
            "fts_heading": [c[0] for c in columns],
            "fts_path": [c[1] for c in columns],
            "fts_text": [c[2] for c in columns],
            "fts_identifiers": [c[3] for c in columns],
        }

        def write(connection: Connection) -> None:
            """Replace the rows and mark the ``fts`` index stale, in one transaction.

            Args:
                connection: The connection.
            """

            def statements() -> None:
                """The delete, the insert and the mark."""
                connection.execute(
                    _DUCKDB_SEARCH_DELETE_CHUNKS,
                    {"manifest": manifest.manifest_id, "chunks": chunks},
                )
                connection.execute(_DUCKDB_SEARCH_INSERT, params)
                connection.execute(_DUCKDB_MARK_STALE)

            in_transaction(connection, statements)

        await self.file.run(write)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        params = {"manifests": list(manifest_ids)}

        def write(connection: Connection) -> None:
            """Delete the rows; mark the ``fts`` index stale when some went.

            Args:
                connection: The connection.
            """

            def statements() -> None:
                """The delete and, if it took rows, the mark."""
                (deleted,) = one_row(connection, _DUCKDB_SEARCH_DELETE_MANIFESTS, params)
                if deleted:
                    connection.execute(_DUCKDB_MARK_STALE)

            in_transaction(connection, statements)

        await self.file.run(write)

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """List the versions held.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID.
        """
        return await self.file.run(
            lambda connection: held_rows(connection, "exactdocs_search", library)
        )

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries with BM25 over the weighted columns.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or not query.terms or limit <= 0:
            return []
        sql = _DUCKDB_SEARCH.format(tags=_DUCKDB_TAGS[tag_filter.match])
        params = {
            "manifests": list(dict.fromkeys(manifest_ids)),
            "terms": " ".join(query.terms),
            "tags": list(tag_filter.tags),
            "limit": limit,
            "heading_weight": HEADING_WEIGHT,
            "path_weight": PATH_WEIGHT,
            "text_weight": TEXT_WEIGHT,
            "identifiers_weight": IDENTIFIERS_WEIGHT,
        }

        def ranked(connection: Connection) -> list[BackendHit]:
            """Rebuild a stale ``fts`` index, then rank.

            Args:
                connection: The connection.

            Returns:
                The hits.
            """
            refresh_fts(connection)
            return [
                BackendHit(manifest_id=m, chunk_id=ChunkId(c), score=float(s))
                for m, c, s in connection.execute(sql, params).fetchall()
            ]

        return await self.file.run(ranked)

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
        if not manifest_ids or not query.terms:
            return {}
        sql = _DUCKDB_COUNT.format(tags=_DUCKDB_TAGS[tag_filter.match])
        params = {
            "manifests": list(dict.fromkeys(manifest_ids)),
            "terms": " ".join(query.terms),
            "tags": list(tag_filter.tags),
        }

        def counted(connection: Connection) -> dict[str, int]:
            """Rebuild a stale ``fts`` index, then count.

            Args:
                connection: The connection.

            Returns:
                The counts.
            """
            refresh_fts(connection)
            return {m: int(n) for m, n in connection.execute(sql, params).fetchall()}

        return await self.file.run(counted)
