import json
from collections.abc import Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any

from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.retrieval.constants import (
    _COUNT,
    _CREATE_NEXT,
    _CREATE_NEXT_TRIGGER,
    _CREATE_TRIGGER,
    _SEARCH,
    FORMAT,
    HEADING_WEIGHT,
    IDENTIFIERS_WEIGHT,
    PATH_WEIGHT,
    PHRASE_CONDITION,
    PHRASED,
    PREFIX_MIN,
    REBUILD_BATCH,
    TAG_CONDITIONS,
    TEXT_WEIGHT,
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
    identifier_tokens,
    phrase_runs,
    phrase_words,
    quoted_phrases,
    search_terms,
)

# The FTS5 table `retrieval_search` (and the trigger that empties it with `retrieval_chunks`) is
# created by an Alembic revision in `exactdocs.bootstrap`. Its rowid is `retrieval_chunks.id`,
# the explicit INTEGER PRIMARY KEY, so one entry exists per stored chunk, not per manifest, and
# neither VACUUM nor a table rebuild can detach an entry from its chunk. The tokenizer keeps
# `-_.` inside a token (see `identifier_tokens`). Columns: heading, path, text, identifiers, and
# the first three split into identifier parts (heading_words, path_words, text_words, #732): the
# split ones rank, the ones as written serve snippets and quoted phrases. Column weights: see
# `HEADING_WEIGHT` and the others in `exactdocs.retrieval.constants`.


_chunks_after = text(
    "SELECT id, heading_path, content FROM retrieval_chunks WHERE id > :after "
    "ORDER BY id LIMIT :limit"
)
_not_in_next = text(
    """
    SELECT c.id, c.heading_path, c.content FROM retrieval_chunks c
    WHERE NOT EXISTS (SELECT 1 FROM retrieval_search_next s WHERE s.rowid = c.id)
    """
)
_insert_next = text(
    "INSERT INTO retrieval_search_next (rowid, heading, path, text, identifiers, heading_words, "
    "path_words, text_words) VALUES (:rowid, :heading, :path, :text, :identifiers, "
    ":heading_words, :path_words, :text_words)"
)

_missing = text(
    """
    SELECT c.id, c.position FROM retrieval_chunks c
    WHERE c.blob_sha = :blob AND c.config_hash = :config
      AND NOT EXISTS (SELECT 1 FROM retrieval_search s WHERE s.rowid = c.id)
    """
)
_insert = text(
    "INSERT INTO retrieval_search (rowid, heading, path, text, identifiers, heading_words, "
    "path_words, text_words) VALUES (:rowid, :heading, :path, :text, :identifiers, "
    ":heading_words, :path_words, :text_words)"
)


def _statements(template: str, *, phrased: bool = False) -> dict[object, Any]:
    """Prepare one statement per tag-match condition from an SQL template.

    Args:
        template: The SQL, with ``{tags}`` where the tag condition goes and ``{phrased}`` and
            ``{phrases}`` where the phrases' CTE and condition go.
        phrased: Whether the query quotes a phrase (`PHRASED`, `PHRASE_CONDITION`).

    Returns:
        The statements by tag match (``None``: no tag filter), ``manifests`` expanding.
    """
    return {
        match: text(
            template.format(
                tags=sql,
                phrased=PHRASED if phrased else "",
                phrases=PHRASE_CONDITION if phrased else "",
            )
        ).bindparams(bindparam("manifests", expanding=True))
        for match, sql in TAG_CONDITIONS.items()
    }


_searches, _counts = _statements(_SEARCH), _statements(_COUNT)
_phrase_searches = _statements(_SEARCH, phrased=True)


def fts_row(rowid: int, heading_path: Sequence[str], content: str) -> dict[str, object]:
    """Return the values of one `retrieval_search` row (migrations freeze their own copy).

    Args:
        rowid: The chunk's row ID in ``retrieval_chunks``.
        heading_path: The chunk's heading path.
        content: The chunk's text.

    Returns:
        The row's column values, by name.
    """
    full = " / ".join(heading_path)
    heading = heading_path[-1] if heading_path else ""
    path = " / ".join(heading_path[:-1])
    return {
        "rowid": rowid,
        "heading": heading,
        "path": path,
        "text": content,
        "identifiers": identifier_tokens(f"{full}\n{content}"),
        "heading_words": identifier_tokens(heading),
        "path_words": identifier_tokens(path),
        "text_words": identifier_tokens(content),
    }


def _rows(chunks: Sequence[Any]) -> list[dict[str, object]]:
    """Turn ``retrieval_chunks`` rows into ``retrieval_search`` rows.

    Args:
        chunks: The chunk rows.

    Returns:
        The values of each index row.
    """
    return [fts_row(c.id, json.loads(c.heading_path), c.content) for c in chunks]


def _match(query: str) -> str | None:
    """FTS5 query: every word as a quoted string, and as a prefix too when it is long, OR-ed.

    Words only hold letters, digits, marks and ``-_.``, so they are quoted for good measure and
    nothing a user typed can reach FTS5's query syntax (`NEAR`, `"`, `(`, `col:`); the only
    operator is the prefix ``*`` this function adds after a word of ``PREFIX_MIN`` characters or
    more (#732). A word matching whole counts twice, as a word and as a prefix.

    Args:
        query: The query text.

    Returns:
        The FTS5 query, or ``None`` when there is no word.
    """
    parts = []
    for term in search_terms(query):
        quoted = '"' + term.replace('"', '""') + '"'
        parts += [quoted, f"{quoted} *"] if len(term) >= PREFIX_MIN else [quoted]
    return " OR ".join(parts) or None


def _string(words: Sequence[str]) -> str:
    """Quote words as one FTS5 string: FTS5 cuts it with the table's tokenizer, a phrase.

    Args:
        words: The words, in order.

    Returns:
        The FTS5 string.
    """
    return '"' + " ".join(words).replace('"', '""') + '"'


def _forms(phrase: str) -> list[tuple[str, ...]]:
    """Spell a quoted phrase the ways FTS5's tokens can hold its words (#695).

    The phrase is matched as ``phrase_words`` cuts words, but the table's tokenizer keeps ``.``
    and ``-`` inside a token (``.env``, ``large.``, ``large...``) and lowercases without
    casefolding (``straße``). So the phrase is asked for as typed, without that punctuation and
    casefolded, each with its first word also behind a dot and its last word also followed by
    one, two or three dots. A word inside the phrase is matched as written in one of those.

    Args:
        phrase: A quoted phrase (``quoted_phrases``): two words or more.

    Returns:
        The distinct spellings, each a tuple of FTS5 tokens.
    """
    typed = tuple(run.lower() for run in phrase_runs(phrase))
    bare = tuple(run.lstrip(".").rstrip(".-") for run in typed)
    forms: dict[tuple[str, ...], None] = {}
    for words in dict.fromkeys((typed, bare, phrase_words(phrase))):
        first, *middle, last = words
        for head in dict.fromkeys((first, f".{first}")):
            for tail in dict.fromkeys((last, f"{last}.", f"{last}..", f"{last}...")):
                forms[head, *middle, tail] = None
    return list(forms)


def _phrase_match(match: str, phrases: Sequence[str]) -> str | None:
    """FTS5 query of the terms AND the quoted phrases (#695), each in the heading, path or text.

    FTS5 cuts each spelling (``_forms``) with the table's tokenizer, so letter case and spacing
    do not count. Every phrase must match (AND).

    Args:
        match: The FTS5 query of the terms (``_match``).
        phrases: The query's phrases (``quoted_phrases``).

    Returns:
        The FTS5 query, or ``None`` when there is no phrase.
    """
    wanted = [
        "{heading path text} : (" + " OR ".join(map(_string, _forms(phrase))) + ")"
        for phrase in phrases
    ]
    return " AND ".join([f"({match})", *wanted]) if wanted else None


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
                _missing, {"blob": chunk_set.blob_sha, "config": chunk_set.config_hash}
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
                await connection.execute(_insert, rows)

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
        match = _match(query)
        if match is None or not manifest_ids:
            return []
        params = self._params(match, query, manifest_ids, tag_filter) | {
            "heading_weight": HEADING_WEIGHT,
            "path_weight": PATH_WEIGHT,
            "text_weight": TEXT_WEIGHT,
            "identifiers_weight": IDENTIFIERS_WEIGHT,
            "limit": limit,
        }
        statements = _phrase_searches if "phrased" in params else _searches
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
        match = _match(query)
        if match is None or not manifest_ids:
            return {}
        params = self._params(match, query, manifest_ids, tag_filter)
        if "phrased" in params:  # a count has no score: the phrases simply join the match
            params["match"] = params.pop("phrased")
        statement = _counts[tag_filter.match if tag_filter.tags else None]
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
            await connection.exec_driver_sql(_CREATE_NEXT)
            await connection.exec_driver_sql(_CREATE_NEXT_TRIGGER)
        after = 0
        while True:
            async with self._writing() as connection:
                batch = (
                    await connection.execute(
                        _chunks_after, {"after": after, "limit": self.rebuild_batch}
                    )
                ).all()
                if not batch:
                    break
                await connection.execute(_insert_next, _rows(batch))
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
            missing = (await connection.execute(_not_in_next)).all()
            if missing:
                await connection.execute(_insert_next, _rows(missing))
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
        if (phrased := _phrase_match(match, quoted_phrases(query))) is not None:
            params["phrased"] = phrased
        if tag_filter.tags:
            params["tags"] = json.dumps(list(tag_filter.tags))
        return params
