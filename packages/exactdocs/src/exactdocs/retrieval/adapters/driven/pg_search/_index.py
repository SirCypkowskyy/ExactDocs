"""The search index: searches, counts and the rebuild."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from sqlalchemy import text

from exactdocs.retrieval.adapters.driven.pg_search._build import Bm25Build
from exactdocs.retrieval.adapters.driven.pg_search._prepared import (
    count_statements,
    search_statements,
)
from exactdocs.retrieval.adapters.driven.pg_search._table import SearchTable
from exactdocs.retrieval.constants._indexes._postgres import (
    _PG_BM25_INDEX_NEXT,
    _PG_BM25_LOCK,
    _PG_BM25_RENAME,
    _PG_WHOLE_IDENTIFIER,
    PG_SEARCH_QUIET_SCANS,
    POSTGRES_HEADLINE,
    POSTGRES_SNIPPET_WORDS,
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
    phrase_words,
    quoted_phrases,
    search_terms,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PgSearchIndex(Bm25Build):
    """Implements ``ports.driven.SearchIndex`` and ``SearchIndexMaintenance`` with `pg_search`.

    Every term of a query is an alternative (OR), scored with BM25 over the global statistics of
    the stored chunks. Snippets come from ``ts_headline``, as PostgreSQL full-text search's do.
    """

    table: SearchTable
    """Writes, rebuilds and versions the rows the BM25 index is built on."""

    async def index(self, chunk_set: ChunkSet) -> None:
        """Index the chunks of this set that have no row yet (the BM25 index follows its table).

        Args:
            chunk_set: A stored chunk set.
        """
        await self.table.index(chunk_set)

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
            "headline": POSTGRES_HEADLINE,
            "words": POSTGRES_SNIPPET_WORDS,
            "limit": limit,
        }
        search = search_statements[self._key(params, tag_filter)]
        async with self.engine.begin() as connection:
            for statement in PG_SEARCH_QUIET_SCANS:
                await connection.exec_driver_sql(statement)
            found = (await connection.execute(search, params)).all()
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
        count = count_statements[self._key(params, tag_filter)]
        async with self.engine.begin() as connection:
            for statement in PG_SEARCH_QUIET_SCANS:
                await connection.exec_driver_sql(statement)
            found = await connection.execute(count, params)
            return {row.manifest_id: row.matches for row in found}

    async def state(self) -> SearchIndexState:
        """Return the table's formats, answered by `pg_search`.

        Returns:
            Both formats and this engine.
        """
        return replace(await self.table.state(), engine=SearchEngine.PG_SEARCH)

    async def rebuild(self) -> RebuiltIndex:
        """Rebuild the table beside the one that answers, index it with BM25, then swap it in.

        It takes turns with a starting process's BM25 build (``_PG_BM25_LOCK``): run together,
        that build would race the swap into a deadlock, or put a second BM25 index on the new
        table.

        Returns:
            The format written and the number of rows.
        """
        async with self.engine.connect() as connection:
            autocommit = await connection.execution_options(isolation_level="AUTOCOMMIT")
            await self._take_turn(autocommit, until_built=False)
            try:
                await self.table.build_next()
                async with self.engine.begin() as writing:
                    # `retrieval_search_next` was just made anew, so an index of that name belongs
                    # to the live table: a rebuild that died between its swap and its rename left
                    # it. Rename it first, or its name would be taken.
                    await writing.exec_driver_sql(_PG_BM25_RENAME)
                    await writing.exec_driver_sql(_PG_BM25_INDEX_NEXT)
                rebuilt = await self.table.swap()
                async with self.engine.begin() as writing:
                    await writing.exec_driver_sql(_PG_BM25_RENAME)
            finally:
                await autocommit.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": _PG_BM25_LOCK}
                )
        return rebuilt

    @staticmethod
    def _key(params: Mapping[str, object], tag_filter: TagFilter) -> tuple[object, bool, bool]:
        """Return which prepared statement a search or count runs (``_statements``).

        Args:
            params: Its parameters (``_params``).
            tag_filter: Tags the chunks must have.

        Returns:
            The tag match, whether the query has whole identifiers and whether it quotes phrases.
        """
        match = tag_filter.match if tag_filter.tags else None
        return match, bool(params["whole"]), "phrases" in params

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
        params: dict[str, object] = {
            "terms": list(terms),
            "wanted": " ".join(terms),
            "whole": " ".join(t for t in terms if _PG_WHOLE_IDENTIFIER.search(t)),
            "manifests": list(manifest_ids),
        }
        if tag_filter.tags:
            params["tags"] = json.dumps(list(tag_filter.tags))
        if phrases := quoted_phrases(query):
            folded = [" ".join(phrase_words(p)) for p in phrases]
            params |= {
                "phrases": list(phrases),
                "phrase_words": " ".join(phrases),
                "folded": folded,
                "folded_words": " ".join(folded),
            }
        return params
