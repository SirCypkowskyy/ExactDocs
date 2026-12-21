"""The PostgreSQL search indexes: full-text search (``tsvector``) and ParadeDB's ``pg_search``."""

import re
from typing import Final

from exactdocs.retrieval.constants._indexes._postgres_words import (
    _PG_BM25_COLUMNS,
    _PG_DOCUMENT,
    _PG_PHRASE_HELD,
    _PG_PHRASE_WORDS,
    _PG_PHRASES_TEMPLATE,
)
from exactdocs.retrieval.constants._indexes._sqlite import (
    HEADING_WEIGHT,
    IDENTIFIERS_WEIGHT,
    PATH_WEIGHT,
    TEXT_WEIGHT,
)

POSTGRES_FORMAT: Final[int] = 1
"""The format the PostgreSQL index is built in, stored in `retrieval_search_format` (revision
0c4e8a2f6b19 records 1). Bump it, as `FORMAT`, when what a row holds changes (`search_row`,
`identifier_tokens`, the text search configuration).
"""
POSTGRES_WEIGHTS: Final[tuple[float, float, float, float]] = (
    IDENTIFIERS_WEIGHT / HEADING_WEIGHT,
    TEXT_WEIGHT / HEADING_WEIGHT,
    PATH_WEIGHT / HEADING_WEIGHT,
    1.0,
)
"""`ts_rank_cd` weights of the D, C, B and A labels (identifiers, text, path, heading): FTS5's
column weights scaled to PostgreSQL's 0 to 1 range, so the columns count in the same proportions.
"""
_PG_CREATE_NEXT: Final[str] = f"""
    CREATE TABLE retrieval_search_next (
        chunk_id integer PRIMARY KEY REFERENCES retrieval_chunks (id) ON DELETE CASCADE,
        heading text COLLATE "C" NOT NULL,
        path text COLLATE "C" NOT NULL,
        body text COLLATE "C" NOT NULL,
        identifiers text COLLATE "C" NOT NULL,
        document tsvector GENERATED ALWAYS AS ({_PG_DOCUMENT}) STORED
    )
"""
"""`exactdocs reindex` fills `retrieval_search_next` beside `retrieval_search`, then renames it over
it. The foreign key drops the row of a chunk deleted meanwhile, as FTS5's trigger does."""
_PG_INDEX_NEXT: Final[str] = (
    "CREATE INDEX retrieval_search_next_document ON retrieval_search_next USING gin (document)"
)
"""Built once the new table is full: faster than keeping it up to date row by row."""
_PG_SWAP: Final[tuple[str, ...]] = (
    "DROP TABLE retrieval_search",
    "ALTER TABLE retrieval_search_next RENAME TO retrieval_search",
    "ALTER INDEX retrieval_search_next_pkey RENAME TO retrieval_search_pkey",
    (
        "ALTER TABLE retrieval_search RENAME CONSTRAINT retrieval_search_next_chunk_id_fkey"
        " TO retrieval_search_chunk_id_fkey"
    ),
    "ALTER INDEX retrieval_search_next_document RENAME TO ix_retrieval_search_document",
)
"""Replace the index with the rebuilt one, under the names revision 0c4e8a2f6b19 gave."""
_PG_QUERY: Final[str] = """
    SELECT
        to_tsquery('simple', string_agg(
            '(' || plainto_tsquery('simple', retrieval_search_words(term))::text || ')', ' | ')
        ) AS query,
        CAST(string_agg(quote_literal(retrieval_search_words(term)), ' | ')
             FILTER (WHERE term ~ ('[A-Za-z0-9\\u0080-\\U0010FFFF][-_.]'
                                   || '[A-Za-z0-9\\u0080-\\U0010FFFF]')) AS tsquery) AS whole
    FROM unnest(CAST(:terms AS text[])) AS term
    WHERE numnode(plainto_tsquery('simple', retrieval_search_words(term))) > 0
"""
"""The search terms as one `tsquery` (``query``): each term parsed as the indexed text is (its
parts must all be there), the terms OR-ed (see `identifier_tokens`). ``whole``: the identifiers
among them (`retry_policy`, `v1.4.0`) as single lexemes, matched only where the identifier is
written whole; its rank is added, as BM25 weighs such a rare token high. Bound values only:
nothing a user typed reaches the query syntax. ``NULL`` when no term has a word, which matches
nothing."""
_PG_SEARCH: Final[str] = """
    WITH q AS MATERIALIZED ({query}),
    ranked AS MATERIALIZED (
        SELECT s.chunk_id AS id, mc.manifest_id AS manifest_id, mc.chunk_id AS chunk_id,
               (ts_rank_cd(CAST(:weights AS real[]), s.document, q.query, 1)
                + coalesce(ts_rank_cd(CAST(:weights AS real[]), s.document, q.whole, 1), 0))
                   AS score
        FROM q CROSS JOIN retrieval_search s
        JOIN retrieval_chunks c ON c.id = s.chunk_id
        JOIN retrieval_manifest_chunks mc
          ON mc.blob_sha = c.blob_sha AND mc.config_hash = c.config_hash
         AND mc.position = c.position
        WHERE s.document @@ q.query AND mc.manifest_id IN :manifests {tags} {phrases}
        ORDER BY score DESC, mc.chunk_id
        LIMIT :limit
    )
    SELECT r.manifest_id, r.chunk_id, r.score,
           CASE WHEN cardinality(regexp_split_to_array(btrim(s.body), '\\s+')) <= :words
                THEN s.body
                ELSE ts_headline('simple', s.body, q.query, :headline) END AS snippet
    FROM ranked r
    JOIN retrieval_search s ON s.chunk_id = r.id
    CROSS JOIN q
    ORDER BY r.score DESC, r.chunk_id
"""
"""Rank and cut to LIMIT first, then build snippets for the survivors only (`ts_headline` reads
the whole text). Rank normalisation 1 divides by the log of a chunk's length, so a short chunk with
the term beats a long one, as BM25's does. A text of ``:words`` words or fewer is its own snippet,
as FTS5 returns it, punctuation included. ``{query}``: `_PG_QUERY`; ``{tags}``: the tag
condition; ``{phrases}``: `_PG_PHRASES` or nothing."""
_PG_PHRASE_QUERY: Final[str] = _PG_PHRASE_WORDS.replace("to_tsvector", "phraseto_tsquery")
"""A quoted phrase (``{}``) as a `tsquery`: its words next to each other, in order."""
_PG_PHRASES: Final[str] = _PG_PHRASES_TEMPLATE.format(
    **{
        column: _PG_PHRASE_HELD.format(
            words=_PG_PHRASE_WORDS.format(f"s.{column}"),
            phrase=_PG_PHRASE_QUERY.format("wanted.phrase"),
            folded=_PG_PHRASE_QUERY.format("wanted.folded"),
        )
        for column in ("heading", "path", "body")
    }
)
"""Keeps the rows that hold every quoted phrase of the query (#695, ``:phrases``, casefolded in
``:folded``), each in the heading, the path or the text: never in `identifiers`, and never across
two columns (the `document` vector puts them end to end). ``:phrase_words`` and ``:folded_words``
(every phrase's words) first narrow the rows through the `document` index; each column is then cut
again for the rows left, and only for the searched manifests' rows: the check names ``mc``, so it
runs once the manifests are joined, never on another library's rows. The terms alone rank them, as
without phrases."""
_PG_COUNT: Final[str] = """
    WITH q AS MATERIALIZED ({query})
    SELECT mc.manifest_id AS manifest_id, count(*) AS matches
    FROM q CROSS JOIN retrieval_search s
    JOIN retrieval_chunks c ON c.id = s.chunk_id
    JOIN retrieval_manifest_chunks mc
      ON mc.blob_sha = c.blob_sha AND mc.config_hash = c.config_hash
     AND mc.position = c.position
    WHERE s.document @@ q.query AND mc.manifest_id IN :manifests {tags} {phrases}
    GROUP BY mc.manifest_id
"""
"""Counts the matches of a search per manifest (``{query}``, ``{tags}``, ``{phrases}``: as
`_PG_SEARCH`)."""
POSTGRES_SNIPPET_WORDS: Final[int] = 24
"""Words in a snippet, as FTS5's ``snippet(..., 24)``: a shorter text is returned whole."""
POSTGRES_HEADLINE: Final[str] = (
    'StartSel="", StopSel="", MaxWords=24, MinWords=12, ShortWord=0, MaxFragments=1,'
    ' FragmentDelimiter=" "'
)
"""`ts_headline` options: a plain-text excerpt of about 24 words around the matches, as FTS5's
``snippet(..., 24)``; the highlights are computed from it like every engine's."""
POSTGRES_TAG_CONDITIONS: Final[dict[str | None, str]] = {
    None: "",
    "any": (
        "AND EXISTS (SELECT 1 FROM json_array_elements_text(mc.tags::json) t"
        " WHERE t IN (SELECT json_array_elements_text(CAST(:tags AS json))))"
    ),
    "all": (
        "AND NOT EXISTS (SELECT 1 FROM json_array_elements_text(CAST(:tags AS json)) wanted"
        " WHERE wanted NOT IN (SELECT json_array_elements_text(mc.tags::json)))"
    ),
}
"""`TAG_CONDITIONS` for PostgreSQL's JSON functions."""
PG_SEARCH_EXTENSION: Final[str] = "pg_search"
"""The PostgreSQL extension (ParadeDB) whose BM25 index the `pg_search` adapter needs."""
_PG_BM25_INDEX: Final[str] = (
    "CREATE INDEX CONCURRENTLY retrieval_search_bm25 ON retrieval_search"
    f" USING bm25 ({_PG_BM25_COLUMNS})"
)
"""The BM25 index over `retrieval_search` (revision 0c4e8a2f6b19's table), made at start when the
database has `pg_search` and the table has no valid BM25 index yet. ``CONCURRENTLY``: imports and
other writers carry on while it is built (outside a transaction, so on an autocommit connection);
a build that died leaves an invalid index, dropped and built again by the next start. The table
and its `document` column stay, so PostgreSQL's full-text search still answers without it."""
_PG_BM25_INDEX_NEXT: Final[str] = (
    "CREATE INDEX retrieval_search_next_bm25 ON retrieval_search_next"
    f" USING bm25 ({_PG_BM25_COLUMNS})"
)
"""`exactdocs reindex` indexes the new table once it is full, before it is swapped in."""
_PG_BM25_RENAME: Final[str] = (
    "ALTER INDEX IF EXISTS retrieval_search_next_bm25 RENAME TO retrieval_search_bm25"
)
"""After the swap the new table's index keeps its name; this gives it the usual one back."""
_PG_BM25_LOCK: Final[int] = 0x45584453_424D3235
"""Session advisory lock key ("EXDSBM25"): processes that start together make the BM25 index once.
The others poll it (``pg_try_advisory_lock``) rather than wait in one statement: a statement that
waits holds a snapshot, which ``CREATE INDEX CONCURRENTLY`` would wait for in turn."""
PG_BM25_POLL_SECONDS: Final[float] = 0.5
"""How often a process waiting for another one's BM25 build looks again."""
PG_SEARCH_QUIET_SCANS: Final[tuple[str, ...]] = (
    "SET LOCAL paradedb.enable_join_custom_scan = off",
    "SET LOCAL paradedb.enable_aggregate_custom_scan = off",
)
"""Run before each search and count, and before the anti-join that finds unindexed chunks: they
join tables that have no BM25 index, so pg_search's join and aggregate scans never apply, and
asking for them writes a WARNING per statement (`JoinScan not used`, `Aggregate Scan (DataFusion)
not used`) to the server log and the client."""
_PG_EXTENSION: Final[str] = """
    SELECT
        EXISTS (SELECT 1 FROM pg_extension WHERE extname = :extension) AS installed,
        EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = :extension) AS available
"""
"""Whether the database has the extension, and whether its server could install it."""
_PG_BM25_INDEXES: Final[str] = """
    SELECT ix.relname AS name, i.indisvalid AS valid FROM pg_index i
    JOIN pg_class ix ON ix.oid = i.indexrelid
    JOIN pg_am am ON am.oid = ix.relam
    WHERE i.indrelid = to_regclass('retrieval_search') AND am.amname = 'bm25'
"""
"""The BM25 indexes of `retrieval_search`, whatever their names, and whether each is valid (one
that a ``CONCURRENTLY`` build left half made is not)."""
FTS5_K1: Final[float] = 1.2
"""FTS5's BM25 term-frequency saturation (``k1``), fixed in SQLite's `bm25()`."""
PG_SEARCH_BOOSTS: Final[tuple[float, ...]] = tuple(
    round(weight * (FTS5_K1 + 1) / (weight + FTS5_K1), 3)
    for weight in (HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT, IDENTIFIERS_WEIGHT)
)
"""Boosts of the heading, path, text and identifiers fields, derived from FTS5's column weights:
``w * (k1 + 1) / (w + k1)``, about 2.08, 1.69, 1 and 0.17. FTS5 multiplies a column's term count
by its weight *before* BM25 saturates it, so one occurrence in a column of weight ``w`` scores
``w * (k1 + 1) / (w + k1)`` times one in the text. Tantivy multiplies each field's whole BM25 score
by its boost instead, so FTS5's raw weights (20 for a heading) would let any word of a short
heading win. With the derived boosts the ranking suite passes and the retrieval eval's BM25
recall matches SQLite's (docs/evals/suite.md#tiers); they follow any change to the FTS5 weights."""
_PG_SEARCH_FIELDS: Final[str] = (
    "s.heading ||| CAST(:{{words}} AS text)::pdb.boost({})"
    " OR s.path ||| CAST(:{{words}} AS text)::pdb.boost({})"
    " OR s.body ||| CAST(:{{words}} AS text)::pdb.boost({})"
    " OR s.identifiers ||| CAST(:{{words}} AS text)::pdb.boost({})"
).format(*PG_SEARCH_BOOSTS)
"""Any of the words (``{words}``: a parameter's name) in any field; each field's BM25 score is
boosted by its weight and the fields' scores add up, as in FTS5's weighted `bm25()`. Each field's
own tokenizer cuts the words. ``|||`` matches tokens: it parses no query syntax."""
_PG_SEARCH_MATCH: Final[str] = f"({_PG_SEARCH_FIELDS.format(words='wanted')})"
"""``:wanted`` holds every search term, joined by spaces."""
_PG_SEARCH_MATCH_WHOLE: Final[str] = (
    f"({_PG_SEARCH_FIELDS.format(words='wanted')} OR {_PG_SEARCH_FIELDS.format(words='whole')})"
)
"""`_PG_SEARCH_MATCH` for a query with whole identifiers (`retry_policy`, `v1.4.0`): ``:whole``
holds them, and they count twice. FTS5 scores each term over the whole row, so the one rare token
`retry_policy` beats `retry` and `policy`; BM25 here scores each field on its own, where a heading
"Retry policy" gets two rare words. Counting the whole identifier again puts the section named
`retry_policy` back first. A query without one uses `_PG_SEARCH_MATCH` (four clauses fewer)."""
_PG_WHOLE_IDENTIFIER: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9\u0080-\U0010FFFF][-_.][A-Za-z0-9\u0080-\U0010FFFF]"
)
"""A search term holding this is a whole identifier (as ``whole`` in `_PG_QUERY`)."""
_PG_SEARCH_BM25: Final[str] = """
    WITH ranked AS MATERIALIZED (
        SELECT s.chunk_id AS id, mc.manifest_id AS manifest_id, mc.chunk_id AS chunk_id,
               pdb.score(s.chunk_id) AS score
        FROM retrieval_search s
        JOIN retrieval_chunks c ON c.id = s.chunk_id
        JOIN retrieval_manifest_chunks mc
          ON mc.blob_sha = c.blob_sha AND mc.config_hash = c.config_hash
         AND mc.position = c.position
        WHERE {match} AND mc.manifest_id IN :manifests {tags} {phrases}
        ORDER BY score DESC, mc.chunk_id
        LIMIT :limit
    ),
    q AS MATERIALIZED ({query})
    SELECT r.manifest_id, r.chunk_id, r.score,
           CASE WHEN cardinality(regexp_split_to_array(btrim(s.body), '\\s+')) <= :words
                THEN s.body
                ELSE ts_headline('simple', s.body, q.query, :headline) END AS snippet
    FROM ranked r
    JOIN retrieval_search s ON s.chunk_id = r.id
    CROSS JOIN q
    ORDER BY r.score DESC, r.chunk_id
"""
"""Rank with `pdb.score` and cut to LIMIT, then build snippets for the survivors only, as
`_PG_SEARCH` does, so both PostgreSQL engines return the same snippets. ``{match}``:
`_PG_SEARCH_MATCH`; ``{query}``: `_PG_QUERY`; ``{tags}``: the tag condition."""
_PG_COUNT_BM25: Final[str] = """
    SELECT mc.manifest_id AS manifest_id, count(*) AS matches
    FROM retrieval_search s
    JOIN retrieval_chunks c ON c.id = s.chunk_id
    JOIN retrieval_manifest_chunks mc
      ON mc.blob_sha = c.blob_sha AND mc.config_hash = c.config_hash
     AND mc.position = c.position
    WHERE {match} AND mc.manifest_id IN :manifests {tags} {phrases}
    GROUP BY mc.manifest_id
"""
"""Counts the matches of a search per manifest (``{match}``, ``{tags}``: as `_PG_SEARCH_BM25`)."""
