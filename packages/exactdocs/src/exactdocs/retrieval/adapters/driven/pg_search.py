"""The search index on PostgreSQL with ParadeDB's `pg_search`: BM25, as FTS5 ranks on SQLite.

It reads the table PostgreSQL's full-text search keeps (`retrieval_search`, revision 0c4e8a2f6b19:
FTS5's four columns, the identifier column included) through a BM25 index on those columns
(`retrieval_search_bm25`), made at start by ``prepare`` when the database has the extension. The
rows are written, rebuilt and versioned by that table's own adapter (``table``): both engines
share them, so a database can move from one to the other without a rebuild. Words are cut as FTS5
cuts them (`_PG_SEARCH_PATTERN`); each field's BM25 score is boosted by FTS5's column weight.
"""

import asyncio
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Protocol

from sqlalchemy import bindparam, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.retrieval.constants._indexes._postgres import (
    _PG_BM25_INDEX,
    _PG_BM25_INDEX_NEXT,
    _PG_BM25_INDEXES,
    _PG_BM25_LOCK,
    _PG_BM25_RENAME,
    _PG_COUNT_BM25,
    _PG_EXTENSION,
    _PG_PHRASES,
    _PG_QUERY,
    _PG_SEARCH_BM25,
    _PG_SEARCH_MATCH,
    _PG_SEARCH_MATCH_WHOLE,
    _PG_WHOLE_IDENTIFIER,
    PG_BM25_POLL_SECONDS,
    PG_SEARCH_EXTENSION,
    PG_SEARCH_QUIET_SCANS,
    POSTGRES_HEADLINE,
    POSTGRES_SNIPPET_WORDS,
    POSTGRES_TAG_CONDITIONS,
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

__all__ = [
    "PgSearchIndex",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Bm25Missing:
    """Why `pg_search` cannot answer in this database."""

    reason: str
    """A sentence for the operator's log."""
    misconfigured: bool
    """The server could do it (the extension is available, or a writing process could build the
    index): probably a mistake, worth a warning. ``False``: the server has no `pg_search`."""


class SearchTable(Protocol):
    """The rows the BM25 index is built on: PostgreSQL's ``retrieval_search``, kept by its adapter.

    ``build_next`` fills ``retrieval_search_next`` beside it; ``swap`` replaces the table with it.
    """

    async def index(self, chunk_set: ChunkSet) -> None:
        """Add the rows of a stored chunk set that has none yet.

        Args:
            chunk_set: A stored chunk set.
        """
        ...

    async def state(self) -> SearchIndexState:
        """Return the format the rows were written in, and the one this build writes.

        Returns:
            Both formats.
        """
        ...

    async def build_next(self) -> None:
        """Fill ``retrieval_search_next`` with the rows of every stored chunk."""
        ...

    async def swap(self) -> RebuiltIndex:
        """Add what was stored meanwhile, then replace ``retrieval_search`` in one transaction.

        Returns:
            The format written and the number of rows.
        """
        ...


def _statements(template: str) -> dict[tuple[object, bool, bool], Any]:
    """Return the statement of each tag condition, with and without whole identifiers or phrases.

    Args:
        template: The SQL, with ``{match}``, ``{query}``, ``{tags}`` and ``{phrases}`` slots.

    Returns:
        One statement per ``POSTGRES_TAG_CONDITIONS`` key, whether the query has a whole
        identifier and whether it quotes a phrase, with the manifests bound as a list.
    """
    return {
        (match, whole, phrased): text(
            template.format(
                match=_PG_SEARCH_MATCH_WHOLE if whole else _PG_SEARCH_MATCH,
                query=_PG_QUERY,
                tags=sql,
                phrases=_PG_PHRASES if phrased else "",
            )
        ).bindparams(bindparam("manifests", expanding=True))
        for match, sql in POSTGRES_TAG_CONDITIONS.items()
        for whole in (False, True)
        for phrased in (False, True)
    }


search_statements, count_statements = _statements(_PG_SEARCH_BM25), _statements(_PG_COUNT_BM25)


@dataclass(frozen=True, slots=True, kw_only=True)
class PgSearchIndex:
    """Implements ``ports.driven.SearchIndex`` and ``SearchIndexMaintenance`` with `pg_search`.

    Every term of a query is an alternative (OR), scored with BM25 over the global statistics of
    the stored chunks. Snippets come from ``ts_headline``, as PostgreSQL full-text search's do.
    """

    engine: AsyncEngine
    """The PostgreSQL database."""
    table: SearchTable
    """Writes, rebuilds and versions the rows the BM25 index is built on."""

    async def prepare(self, *, create: bool) -> Bm25Missing | None:
        """Make sure a valid BM25 index exists, or say why `pg_search` cannot answer here.

        The index is built ``CONCURRENTLY``, so imports and other writers go on meanwhile (a first
        start on a large index takes a while). Processes that start together take turns through
        a session advisory lock, so it is built once; a build a crash left invalid is dropped and
        built again.

        Args:
            create: Build the index when it is missing (``False``: a read-only process).

        Returns:
            ``None`` when the index answers, else why not.
        """
        async with self.engine.connect() as connection:
            found = (
                await connection.execute(text(_PG_EXTENSION), {"extension": PG_SEARCH_EXTENSION})
            ).one()
            if not found.installed:
                return (
                    Bm25Missing(
                        reason=f"the {PG_SEARCH_EXTENSION} extension is available but not "
                        f"installed in this database (CREATE EXTENSION {PG_SEARCH_EXTENSION} "
                        "CASCADE adds it)",
                        misconfigured=True,
                    )
                    if found.available
                    else Bm25Missing(
                        reason=f"this PostgreSQL server has no {PG_SEARCH_EXTENSION} extension",
                        misconfigured=False,
                    )
                )
            if await self._valid_index(connection):
                return None
            if not create:
                return Bm25Missing(
                    reason="the BM25 index is missing and this read-only process may not build it",
                    misconfigured=True,
                )
            return await self._build_once(connection)

    async def _build_once(self, connection: AsyncConnection) -> Bm25Missing | None:
        """Build the BM25 index unless another process does, or did meanwhile.

        A build that fails (a deadlock, a cancel, a full disk) does not stop the process: what it
        left is dropped and the caller falls back to full-text search over the same rows; the next
        start tries again.

        Args:
            connection: A connection of its own; its open transaction is ended first.

        Returns:
            ``None`` when a valid index exists, else why not.
        """
        await connection.commit()  # the checks above opened a transaction
        autocommit = await connection.execution_options(isolation_level="AUTOCOMMIT")
        if not await self._take_turn(autocommit, until_built=True):
            return None  # another process built it
        try:
            indexes = (await autocommit.execute(text(_PG_BM25_INDEXES))).all()
            if any(index.valid for index in indexes):
                return None
            await self._drop_invalid(autocommit)  # left by a build that died
            try:
                await autocommit.exec_driver_sql(_PG_BM25_INDEX)
            except DBAPIError as error:
                await self._drop_invalid(autocommit)
                return Bm25Missing(
                    reason=f"building the BM25 index failed ({type(error.orig).__name__}: "
                    f"{str(error.orig).strip()}); the next start tries again",
                    misconfigured=True,
                )
        finally:
            await autocommit.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": _PG_BM25_LOCK}
            )
        return None

    async def _take_turn(self, autocommit: AsyncConnection, *, until_built: bool) -> bool:
        """Take ``_PG_BM25_LOCK`` for this session: the BM25 index's builds take turns.

        Polled with ``pg_try_advisory_lock``: a statement waiting for the lock would hold a
        snapshot that a ``CREATE INDEX CONCURRENTLY`` in the holder waits for.

        Args:
            autocommit: A connection in autocommit mode; the lock is held by its session.
            until_built: Stop waiting, without the lock, once a valid index exists.

        Returns:
            Whether the lock was taken (the caller releases it).
        """
        while not await autocommit.scalar(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": _PG_BM25_LOCK}
        ):
            if until_built and await self._valid_index(autocommit):
                return False
            await asyncio.sleep(PG_BM25_POLL_SECONDS)
        return True

    @staticmethod
    async def _drop_invalid(autocommit: AsyncConnection) -> None:
        """Drop the invalid BM25 indexes a ``CONCURRENTLY`` build left behind.

        Args:
            autocommit: A connection in autocommit mode.
        """
        for index in (await autocommit.execute(text(_PG_BM25_INDEXES))).all():
            if not index.valid:
                await autocommit.exec_driver_sql(
                    f'DROP INDEX CONCURRENTLY IF EXISTS "{index.name}"'
                )

    @staticmethod
    async def _valid_index(connection: AsyncConnection) -> bool:
        """Tell whether `retrieval_search` has a valid BM25 index.

        Args:
            connection: Any connection to the database.

        Returns:
            Whether one of its BM25 indexes is valid.
        """
        return any(index.valid for index in await connection.execute(text(_PG_BM25_INDEXES)))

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
