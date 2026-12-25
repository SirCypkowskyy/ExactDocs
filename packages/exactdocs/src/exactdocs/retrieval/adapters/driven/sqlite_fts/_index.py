"""The search index: writes, searches and the rebuild beside the index that answers."""

import json
from collections.abc import Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite_fts._prepared import (
    chunks_after,
    count_statements,
    insert_next,
    insert_rows,
    missing_chunks,
    not_in_next,
    phrase_statements,
    search_statements,
)
from exactdocs.retrieval.adapters.driven.sqlite_fts._queries import fts_match, phrase_match
from exactdocs.retrieval.adapters.driven.sqlite_fts._rows import fts_row, fts_rows
from exactdocs.retrieval.constants._indexes._sqlite import (
    _CREATE_NEXT,
    _CREATE_NEXT_TRIGGER,
    _CREATE_TRIGGER,
    FORMAT,
    FTS5_TABLE,
    REBUILD_BATCH,
)
from exactdocs.retrieval.models import (
    ChunkId,
    ChunkSet,
    ManifestHit,
    RebuiltIndex,
    SearchEngine,
    SearchHit,
    SearchIndexState,
    TagFilter,
    highlights,
    quoted_phrases,
    search_terms,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteSearchIndex:
    """Implements ``ports.driven.SearchIndex`` with SQLite FTS5 and its ``bm25()`` ranking.

    BM25 statistics are global over the stored chunks (content is deduplicated across versions).
    The index keeps its own copy of the text, which costs disk but lets ``snippet()`` work. A
    query's terms are alternatives; its quoted phrases must all be there (`PHRASED`).
    """

    engine: AsyncEngine
    """The application database."""
    rebuild_batch: int = REBUILD_BATCH
    """Chunks indexed per write transaction while a rebuild fills the new index."""

    async def index(self, chunk_set: ChunkSet) -> None:
        """Index the chunks of this set that have no entry yet.

        One write transaction per set (about 3 ms): thousands of new sets take seconds. Batch
        them behind this method if import time ever shows it.

        Args:
            chunk_set: The stored chunk set.
        """
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            missing = await connection.execute(
                missing_chunks, {"blob": chunk_set.blob_sha, "config": chunk_set.config_hash}
            )
            rows = [
                fts_row(
                    rowid,
                    chunk_set.chunks[position].heading_path,
                    chunk_set.chunks[position].content,
                )
                for rowid, position in missing
            ]
            if rows:
                await connection.execute(insert_rows, rows)

    async def search(
        self, manifest_id: str, query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[SearchHit]:
        """Return the manifest's best matches; the manifest's rows decide what is visible.

        Args:
            manifest_id: The manifest searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first.
        """
        found = await self.search_many([manifest_id], query, tag_filter, limit)
        return [f.hit for f in found]

    async def search_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[ManifestHit]:
        """Return the best matches of any of the manifests: one query, one global BM25 scale.

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first, each naming its manifest.
        """
        match = fts_match(search_terms(query))
        if match is None or not manifest_ids:
            return []
        params = self._params(match, query, manifest_ids, tag_filter) | {"limit": limit}
        statements = phrase_statements if "phrased" in params else search_statements
        statement = statements[tag_filter.match if tag_filter.tags else None]
        async with self.engine.connect() as connection:
            found = (await connection.execute(statement, params)).all()
        terms = search_terms(query)
        return [
            ManifestHit(
                manifest_id=row.manifest_id,
                hit=SearchHit(
                    chunk_id=ChunkId(row.chunk_id),
                    score=row.score,
                    snippet=row.snippet,
                    highlights=highlights(row.snippet, terms),
                ),
            )
            for row in found
        ]

    async def count_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Return the number of matching chunks per manifest, in one query.

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many chunks match, by manifest ID.
        """
        match = fts_match(search_terms(query))
        if match is None or not manifest_ids:
            return {}
        params = self._params(match, query, manifest_ids, tag_filter)
        if "phrased" in params:  # a count has no score: the phrases simply join the match
            params["match"] = params.pop("phrased")
        statement = count_statements[tag_filter.match if tag_filter.tags else None]
        async with self.engine.connect() as connection:
            found = await connection.execute(statement, params)
            return {row.manifest_id: row.matches for row in found}

    async def state(self) -> SearchIndexState:
        """Return the format recorded with the index and the one this build writes.

        Returns:
            The stored and current formats and the engine.
        """
        async with self.engine.connect() as connection:
            stored = await connection.scalar(text("SELECT format FROM retrieval_search_format"))
        return SearchIndexState(
            stored_format=stored, current_format=FORMAT, engine=SearchEngine.FTS5
        )

    async def rebuild(self) -> RebuiltIndex:
        """Build ``retrieval_search_next`` of every stored chunk, then swap it in (`swap`).

        Returns:
            The new index's format and how many chunks it holds.
        """
        await self.build_next()
        return await self.swap()

    async def build_next(self) -> None:
        """Fill a new index beside the one that answers, ``REBUILD_BATCH`` chunks per transaction.

        Searches and imports go on meanwhile: each batch holds the write lock for milliseconds,
        and readers never wait in WAL mode. A rebuild that died left its table: it starts over.
        """
        async with self._writing() as connection:
            await connection.exec_driver_sql(
                "DROP TRIGGER IF EXISTS retrieval_chunks_search_next_delete"
            )
            await connection.exec_driver_sql("DROP TABLE IF EXISTS retrieval_search_next")
            await connection.exec_driver_sql(_CREATE_NEXT.format(fts5=FTS5_TABLE))
            await connection.exec_driver_sql(_CREATE_NEXT_TRIGGER)
        after = 0
        while True:
            async with self._writing() as connection:
                batch = (
                    await connection.execute(
                        chunks_after, {"after": after, "limit": self.rebuild_batch}
                    )
                ).all()
                if not batch:
                    break
                await connection.execute(insert_next, fts_rows(batch))
            after = batch[-1].id
        async with self._writing() as connection:  # merge the b-trees: faster searches after
            await connection.exec_driver_sql(
                "INSERT INTO retrieval_search_next(retrieval_search_next) VALUES ('optimize')"
            )

    async def swap(self) -> RebuiltIndex:
        """Add what was indexed since `build_next` began, then replace the index in one step.

        One write transaction: a search sees the old index or the new one, never a mix.

        Returns:
            The format the index is now in and how many chunks it holds.
        """
        async with self._writing() as connection:
            missing = (await connection.execute(not_in_next)).all()
            if missing:
                await connection.execute(insert_next, fts_rows(missing))
            for statement in (
                "DROP TRIGGER retrieval_chunks_search_next_delete",
                "DROP TRIGGER retrieval_chunks_search_delete",
                "DROP TABLE retrieval_search",
                "ALTER TABLE retrieval_search_next RENAME TO retrieval_search",
                _CREATE_TRIGGER,
            ):
                await connection.exec_driver_sql(statement)
            await connection.execute(
                text(
                    "INSERT INTO retrieval_search_format (id, format) VALUES (1, :format) "
                    "ON CONFLICT (id) DO UPDATE SET format = excluded.format"
                ),
                {"format": FORMAT},
            )
            entries = await connection.scalar(text("SELECT count(*) FROM retrieval_search"))
        return RebuiltIndex(format=FORMAT, entries=entries or 0)

    def _writing(self) -> AbstractAsyncContextManager[AsyncConnection]:
        """Begin a write transaction with BEGIN IMMEDIATE, so it never fails to upgrade a lock.

        Returns:
            The transaction's connection, as a context manager.
        """
        return self.engine.execution_options(begin_immediate=True).begin()

    @staticmethod
    def _params(
        match: str, query: str, manifest_ids: Sequence[str], tag_filter: TagFilter
    ) -> dict[str, object]:
        """Bind the parameters of a search or count statement.

        Args:
            match: The FTS5 query of the terms.
            query: The query text, whose quoted phrases (if any) are bound as ``phrases``.
            manifest_ids: The manifests searched.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            The parameters, with ``tags`` as JSON when the filter has tags and ``phrased``
            (`PHRASED`) when the query quotes a phrase.
        """
        params: dict[str, object] = {"match": match, "manifests": list(manifest_ids)}
        if (phrased := phrase_match(match, quoted_phrases(query))) is not None:
            params["phrased"] = phrased
        if tag_filter.tags:
            params["tags"] = json.dumps(list(tag_filter.tags))
        return params
