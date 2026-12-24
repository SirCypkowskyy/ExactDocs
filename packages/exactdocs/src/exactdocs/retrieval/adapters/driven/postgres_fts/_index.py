"""The search index: writes, searches and the rebuild beside the index that answers."""

import json
from collections.abc import Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.retrieval.adapters.driven.postgres_fts._prepared import (
    chunks_after,
    count_statements,
    insert_next,
    insert_rows,
    missing_chunks,
    not_in_next,
    search_statements,
)
from exactdocs.retrieval.adapters.driven.postgres_fts._rows import search_row, search_rows
from exactdocs.retrieval.constants._indexes._postgres import (
    _PG_CREATE_NEXT,
    _PG_INDEX_NEXT,
    _PG_SWAP,
    POSTGRES_FORMAT,
    POSTGRES_HEADLINE,
    POSTGRES_SNIPPET_WORDS,
    POSTGRES_WEIGHTS,
)
from exactdocs.retrieval.constants._indexes._sqlite import REBUILD_BATCH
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
    phrase_words,
    quoted_phrases,
    search_terms,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PostgresSearchIndex:
    """Implements ``ports.driven.SearchIndex`` with PostgreSQL full-text search.

    Every term of a query is an alternative (OR), ranked with ``ts_rank_cd`` over FTS5's column
    weights; snippets come from ``ts_headline``. The index keeps its own copy of the text. Every
    quoted phrase must be there (`_PG_PHRASES`).
    """

    engine: AsyncEngine
    """The PostgreSQL database."""
    rebuild_batch: int = REBUILD_BATCH
    """Chunks per transaction while ``exactdocs reindex`` fills the new index."""
    write_settings: tuple[str, ...] = ()
    """``SET LOCAL`` statements run before indexing a chunk set: with `pg_search` answering, its
    ``PG_SEARCH_QUIET_SCANS``, so the anti-join over the indexed table logs no warning."""

    async def index(self, chunk_set: ChunkSet) -> None:
        """Index the chunks of this set that have no row yet.

        Args:
            chunk_set: A stored chunk set.
        """
        async with self._writing() as connection:
            for statement in self.write_settings:
                await connection.exec_driver_sql(statement)
            missing = await connection.execute(
                missing_chunks, {"blob": chunk_set.blob_sha, "config": chunk_set.config_hash}
            )
            rows = [
                search_row(
                    chunk_id,
                    chunk_set.chunks[position].heading_path,
                    chunk_set.chunks[position].content,
                )
                for chunk_id, position in missing
            ]
            if rows:
                await connection.execute(insert_rows, rows)

    async def search(
        self, manifest_id: str, query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[SearchHit]:
        """Return the manifest's best matches; the manifest's rows decide what is visible.

        Args:
            manifest_id: The manifest searched.
            query: What the caller typed.
            tag_filter: Tags the chunks must have.
            limit: How many hits at most.

        Returns:
            The hits, best first.
        """
        found = await self.search_many([manifest_id], query, tag_filter, limit)
        return [f.hit for f in found]

    async def search_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[ManifestHit]:
        """Return the best matches of any of the manifests, in one query.

        Args:
            manifest_ids: The manifests searched.
            query: What the caller typed.
            tag_filter: Tags the chunks must have.
            limit: How many hits at most, over all manifests.

        Returns:
            The hits with their manifests, best first.
        """
        terms = search_terms(query)
        if not terms or not manifest_ids:
            return []
        params = self._params(terms, query, manifest_ids, tag_filter) | {
            "weights": list(POSTGRES_WEIGHTS),
            "headline": POSTGRES_HEADLINE,
            "words": POSTGRES_SNIPPET_WORDS,
            "limit": limit,
        }
        statement = search_statements[
            tag_filter.match if tag_filter.tags else None, "phrases" in params
        ]
        async with self.engine.connect() as connection:
            found = (await connection.execute(statement, params)).all()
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
            query: What the caller typed.
            tag_filter: Tags the chunks must have.

        Returns:
            Matches per manifest; a manifest without any is left out.
        """
        terms = search_terms(query)
        if not terms or not manifest_ids:
            return {}
        params = self._params(terms, query, manifest_ids, tag_filter)
        statement = count_statements[
            tag_filter.match if tag_filter.tags else None, "phrases" in params
        ]
        async with self.engine.connect() as connection:
            found = await connection.execute(statement, params)
            return {row.manifest_id: row.matches for row in found}

    async def state(self) -> SearchIndexState:
        """Return the format recorded with the index and the one this build writes.

        Returns:
            Both formats.
        """
        async with self.engine.connect() as connection:
            stored = await connection.scalar(text("SELECT format FROM retrieval_search_format"))
        return SearchIndexState(
            stored_format=stored, current_format=POSTGRES_FORMAT, engine=SearchEngine.POSTGRES_FTS
        )

    async def rebuild(self) -> RebuiltIndex:
        """Build ``retrieval_search_next`` of every stored chunk, then swap it in.

        Returns:
            The format written and the number of rows.
        """
        await self.build_next()
        return await self.swap()

    async def build_next(self) -> None:
        """Fill a new index beside the one that answers, ``rebuild_batch`` chunks at a time.

        Searches and imports go on meanwhile. A rebuild that died left its table: it starts over.
        """
        async with self._writing() as connection:
            await connection.exec_driver_sql("DROP TABLE IF EXISTS retrieval_search_next")
            await connection.exec_driver_sql(_PG_CREATE_NEXT)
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
                await connection.execute(insert_next, search_rows(batch))
            after = batch[-1].id
        async with self._writing() as connection:
            await connection.exec_driver_sql(_PG_INDEX_NEXT)

    async def swap(self) -> RebuiltIndex:
        """Add what was indexed since ``build_next`` began, then replace the index in one step.

        One transaction: a search sees the old index or the new one, never a mix.

        Returns:
            The format written and the number of rows.
        """
        async with self._writing() as connection:
            missing = (await connection.execute(not_in_next)).all()
            if missing:
                await connection.execute(insert_next, search_rows(missing))
            for statement in _PG_SWAP:
                await connection.exec_driver_sql(statement)
            await connection.execute(
                text(
                    "INSERT INTO retrieval_search_format (id, format) VALUES (1, :format) "
                    "ON CONFLICT (id) DO UPDATE SET format = excluded.format"
                ),
                {"format": POSTGRES_FORMAT},
            )
            entries = await connection.scalar(text("SELECT count(*) FROM retrieval_search"))
        return RebuiltIndex(format=POSTGRES_FORMAT, entries=entries or 0)

    def _writing(self) -> AbstractAsyncContextManager[AsyncConnection]:
        """Return a transaction that takes turns with the other writers (``begin_immediate``).

        Returns:
            The transaction's connection, as a context manager.
        """
        return self.engine.execution_options(begin_immediate=True).begin()

    @staticmethod
    def _params(
        terms: Sequence[str], query: str, manifest_ids: Sequence[str], tag_filter: TagFilter
    ) -> dict[str, object]:
        """Return the parameters every search and count binds.

        Args:
            terms: The query's search terms.
            query: What the caller typed, whose quoted phrases are bound (``phrases``).
            manifest_ids: The manifests searched.
            tag_filter: Tags the chunks must have.

        Returns:
            The parameters; ``phrases``, ``phrase_words`` and their casefolded ``folded`` and
            ``folded_words`` only when the query quotes a phrase.
        """
        params: dict[str, object] = {"terms": list(terms), "manifests": list(manifest_ids)}
        if phrases := quoted_phrases(query):
            folded = [" ".join(phrase_words(p)) for p in phrases]
            params |= {
                "phrases": list(phrases),
                "phrase_words": " ".join(phrases),
                "folded": folded,
                "folded_words": " ".join(folded),
            }
        if tag_filter.tags:
            params["tags"] = json.dumps(list(tag_filter.tags))
        return params
