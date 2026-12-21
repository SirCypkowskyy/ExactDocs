"""The SQLite FTS5 search index, and the BM25 column weights the other indexes reuse."""

from typing import Final

FORMAT: Final[int] = 3
"""The format this build writes, stored in `retrieval_search_format` by every rebuild. Bump it when
what an entry holds changes but the table keeps its columns (`fts_row`, `identifier_tokens`, the
tokenizer): old entries keep answering, built the old way, until `exactdocs reindex`, and the
release notes say "requires reindex" (docs/releasing/upgrades.md). A change of columns needs an
Alembic revision that rebuilds the table instead (as a91c4e7b3d02 and 9c3e5a7f1d24 did), since
these queries name them. Format 3 (#732, 9c3e5a7f1d24) added the heading, path and text split
into identifier parts (`heading_words`, `path_words`, `text_words`).
"""
PREFIX_MIN: Final[int] = 4
"""The shortest query term that also matches as the start of a longer token (`tokenizer` finds
`tokenizers`, #732); a shorter one would match too much."""
REBUILD_BATCH: Final[int] = 500
"""Chunks per write transaction while the new index is built."""
_CREATE_NEXT: Final[str] = "CREATE VIRTUAL TABLE retrieval_search_next USING {fts5}"
"""`exactdocs reindex` builds `retrieval_search_next` beside `retrieval_search`, then renames it
over it. Same definition as the latest Alembic revision's (``{fts5}``: `FTS5_TABLE`). While it is
built, a
trigger deletes from it the chunks deleted meanwhile, so a reused chunk id never keeps the old
text.
"""
_FTS_INSERT: Final[str] = "INSERT INTO {table} (rowid, {columns}) VALUES (:rowid, {values})"
"""Adds one row of `fts_row` to `retrieval_search` or `retrieval_search_next` (``{columns}``:
`FTS_NAMES`; ``{values}``: their names as parameters)."""
_CREATE_NEXT_TRIGGER: Final[str] = """
    CREATE TRIGGER retrieval_chunks_search_next_delete AFTER DELETE ON retrieval_chunks
    BEGIN
        DELETE FROM retrieval_search_next WHERE rowid = old.id;
    END
"""
"""Keeps the index being rebuilt in step when a chunk is deleted during the rebuild."""
_CREATE_TRIGGER: Final[str] = """
    CREATE TRIGGER retrieval_chunks_search_delete AFTER DELETE ON retrieval_chunks
    BEGIN
        DELETE FROM retrieval_search WHERE rowid = old.id;
    END
"""
"""Removes a deleted chunk from the search index."""
_SEARCH: Final[str] = """
    WITH {phrased} ranked AS MATERIALIZED (
        SELECT c.id AS id, mc.manifest_id AS manifest_id, mc.chunk_id AS chunk_id,
               -bm25(retrieval_search, {weights}) AS score
        FROM retrieval_search
        JOIN retrieval_chunks c ON c.id = retrieval_search.rowid
        JOIN retrieval_manifest_chunks mc
          ON mc.blob_sha = c.blob_sha AND mc.config_hash = c.config_hash
         AND mc.position = c.position
        WHERE retrieval_search MATCH :match AND mc.manifest_id IN :manifests {tags} {phrases}
        ORDER BY score DESC, mc.chunk_id
        LIMIT :limit
    )
    SELECT r.manifest_id, r.chunk_id, r.score,
           snippet(retrieval_search, 2, '', '', '', 24) AS snippet
    FROM ranked r
    CROSS JOIN retrieval_search ON retrieval_search.rowid = r.id
    WHERE retrieval_search MATCH :match
    ORDER BY r.score DESC, r.chunk_id
"""
"""Rank first and cut to LIMIT, then build snippets for the survivors only (``{weights}``:
`FTS_WEIGHTS`; ``{tags}``: the tag condition; ``{phrased}`` and ``{phrases}``: `PHRASED` and
`PHRASE_CONDITION`, or nothing).
The heading, path and text as written weigh nothing: they serve the snippet and quoted phrases,
and the same three split into identifier parts rank (#732). MATERIALIZED and CROSS JOIN pin that
order: left to itself the planner can scan the FTS table on the outside and re-run the ranking
for every match (seconds instead of milliseconds).
"""
_COUNT: Final[str] = """
    SELECT mc.manifest_id AS manifest_id, count(*) AS matches
    FROM retrieval_search
    JOIN retrieval_chunks c ON c.id = retrieval_search.rowid
    JOIN retrieval_manifest_chunks mc
      ON mc.blob_sha = c.blob_sha AND mc.config_hash = c.config_hash
     AND mc.position = c.position
    WHERE retrieval_search MATCH :match AND mc.manifest_id IN :manifests {tags}
    GROUP BY mc.manifest_id
"""
"""Counts the matches of a search per manifest (``{tags}``: the tag condition). A query that
quotes a phrase is counted with ``:match`` its terms AND its phrases (``:phrased``), which only
narrows the matches: a count has no score."""
PHRASED: Final[str] = """
    phrased AS MATERIALIZED (
        SELECT rowid AS id FROM retrieval_search WHERE retrieval_search MATCH :phrased
    ),
"""
"""The chunks that hold every quoted phrase of the query (#695), anywhere in the index:
``:phrased`` is the terms' FTS5 query AND each phrase on the heading, path and text columns (never
`identifiers`, whose identifier parts would make words that are not next to each other look
adjacent). One pass of FTS5 over its doclists, no `bm25()`: tens of milliseconds for a common
phrase where a ``rowid IN (... MATCH phrase)`` subquery took seconds (the planner drove the ranking
from it, row by row)."""
PHRASE_CONDITION: Final[str] = "AND +retrieval_search.rowid IN (SELECT id FROM phrased)"
"""Keeps the ranked matches of the terms that are in `PHRASED`: the phrases narrow the matches but
leave their `bm25()` scores to the terms, so a quoted query ranks as its words do. The unary ``+``
keeps the planner scanning the terms' matches (``rowid IN`` would otherwise drive FTS5 one row at a
time, each re-running `bm25()`'s statistics); the list is checked as each match is read."""
# FTS5 adds the weighted term counts of all columns *before* BM25 saturates them, so a repeated
# word in the body can drown a heading hit.
HEADING_WEIGHT: Final[float] = 20.0
"""BM25 weight of a section's own heading: a section that *defines* a term outranks the
sub-sections that merely sit under a heading naming it (ranking suite: ``docker`` finds "Docker",
not "Docker > Troubleshooting").
"""
PATH_WEIGHT: Final[float] = 4.0
"""BM25 weight of a section's ancestor headings: "docker troubleshooting" still finds the
sub-section, because the path still counts.
"""
TEXT_WEIGHT: Final[float] = 1.0
"""BM25 weight of a section's text."""
IDENTIFIERS_WEIGHT: Final[float] = 0.1
"""BM25 weight of the identifiers column. It repeats every word (and adds its parts), so it only
gets a small weight: it makes camelCase and snake_case parts findable without counting twice.
"""
FTS_COLUMNS: Final[tuple[tuple[str, float], ...]] = (
    ("heading", 0.0),
    ("path", 0.0),
    ("text", 0.0),
    ("identifiers", IDENTIFIERS_WEIGHT),
    ("heading_words", HEADING_WEIGHT),
    ("path_words", PATH_WEIGHT),
    ("text_words", TEXT_WEIGHT),
)
"""The FTS5 index's columns in table order, each with its ``bm25()`` weight: SQLite's
`retrieval_search` and libSQL's ``<prefix>_search`` are made, filled (``fts_row`` names the same
columns) and ranked from it. The heading, path and text as written weigh nothing: they serve
snippets and quoted phrases. Their identifier parts (``*_words``, #732) rank. A change here is a
change of columns: an Alembic revision and `FORMAT` (docs/releasing/upgrades.md)."""
FTS_NAMES: Final[str] = ", ".join(name for name, _ in FTS_COLUMNS)
"""The columns, in order, for a CREATE or an INSERT."""
FTS_WEIGHTS: Final[str] = ", ".join(str(weight) for _, weight in FTS_COLUMNS)
"""The columns' weights, in order, as ``bm25()`` takes them."""
FTS5_TABLE: Final[str] = f"fts5({FTS_NAMES}, tokenize = \"unicode61 tokenchars '-_.'\")"
"""What every FTS5 table of the index is made ``USING``: the columns, and a tokenizer that keeps
``-_.`` inside a token (see ``identifier_tokens``)."""
TAG_CONDITIONS: Final[dict[str | None, str]] = {
    None: "",
    "any": (
        "AND EXISTS (SELECT 1 FROM json_each(mc.tags)"
        " WHERE value IN (SELECT value FROM json_each(:tags)))"
    ),
    "all": (
        "AND NOT EXISTS (SELECT 1 FROM json_each(:tags) wanted"
        " WHERE wanted.value NOT IN (SELECT value FROM json_each(mc.tags)))"
    ),
}
"""The SQL condition of each tag match (``TagMatch`` value; None: no filter). It sits in WHERE, so
it is applied before ORDER BY ... LIMIT.
"""
