"""How the PostgreSQL indexes cut text into words: the document, phrases, pg_search's tokenizer."""

from typing import Final

_PG_DOCUMENT: Final[str] = (
    "setweight(to_tsvector('simple'::regconfig, retrieval_search_words(heading)), 'A')"
    " || setweight(to_tsvector('simple'::regconfig, retrieval_search_words(path)), 'B')"
    " || setweight(to_tsvector('simple'::regconfig, retrieval_search_words(body)), 'C')"
    " || setweight(to_tsvector('simple'::regconfig, retrieval_search_words(identifiers)), 'D')"
)
"""The computed `document` column: the `simple` configuration (no stemming or stop words, like
FTS5's `unicode61`), heading A, path B, text C, identifiers D (as revision 0c4e8a2f6b19). Each
column goes through `retrieval_search_words` (that revision's SQL function) first: everything but
ASCII letters and digits, non-ASCII characters (whatever the database's LC_CTYPE) and `-_.` becomes
a space and an underscore inside a word a hyphen, so PostgreSQL's
parser cuts words as FTS5's `tokenchars '-_.'` does (`/v1/tokens` holds `tokens`; `retry_policy`
stays whole as `retry-policy`, its parts as well)."""
_PG_PHRASE_WORDS: Final[str] = (
    "to_tsvector('simple'::regconfig, regexp_replace(regexp_replace(retrieval_search_words({}),"
    " '([A-Za-z0-9\\u0080-\\U0010FFFF])[-.]+(?=[A-Za-z0-9\\u0080-\\U0010FFFF])', '\\1', 'g'),"
    " '(?<=[A-Za-z0-9\\u0080-\\U0010FFFF])_+|_+(?=[A-Za-z0-9\\u0080-\\U0010FFFF])', 'u5f', 'g'))"
)
"""The words of a column or a phrase (``{}``) as a quoted phrase matches them (#695): cut as the
index cuts them (`retrieval_search_words`), each identifier one word. PostgreSQL's parser writes
`retry-policy` and then its parts `retry` and `policy` at the next positions, which would let the
phrase "policy first" match `retry_policy first`: joining the identifier's parts first
(`retrypolicy`) keeps it one word. The parser also drops an underscore at a word's edge
(`foo_`, `__init__`), which ``phrase_words`` keeps: it is spelled out (``u5f``) first."""
_PG_PHRASE_QUERY: Final[str] = _PG_PHRASE_WORDS.replace("to_tsvector", "phraseto_tsquery")
"""A quoted phrase (``{}``) as a `tsquery`: its words next to each other, in order."""
_PG_PHRASE_HELD: Final[str] = "{words} @@ ({phrase} || {folded})"
"""One column's words (``{words}``: `_PG_PHRASE_WORDS` of it) hold one phrase as typed
(``{phrase}``) or casefolded (``{folded}``): PostgreSQL only lowercases, so `Straße groß` also asks
for `strasse gross`, as ``phrase_words`` reads it."""
_PG_PHRASES_TEMPLATE: Final[str] = """
    AND s.document @@ (
        plainto_tsquery('simple'::regconfig, retrieval_search_words(:phrase_words))
        || plainto_tsquery('simple'::regconfig, retrieval_search_words(:folded_words))
    )
    AND NOT EXISTS (
        SELECT 1
        FROM unnest(CAST(:phrases AS text[]), CAST(:folded AS text[])) AS wanted (phrase, folded)
        WHERE mc.manifest_id IS NOT NULL AND NOT ({heading} OR {path} OR {body})
    )
"""
"""`_PG_PHRASES` before its column conditions (``{heading}``, ``{path}``, ``{body}``) are filled."""
_PG_SEARCH_PATTERN: Final[str] = r"[A-Za-z0-9_.\-\x{80}-\x{10FFFF}]+"
"""What a word is to the BM25 index (a Rust regular expression): ASCII letters and digits, every
non-ASCII character and `-_.`, as FTS5's `unicode61 tokenchars '-_.'` and PostgreSQL's
`retrieval_search_words` cut words (`retry_policy`, `v1.4.0` and `--dry-run` stay whole;
`/v1/tokens` holds `v1` and `tokens`)."""
_PG_SEARCH_WORDS: Final[str] = f"pdb.regex_pattern('{_PG_SEARCH_PATTERN}', 'ascii_folding=true')"
"""The tokenizer of the heading, path and text fields: `_PG_SEARCH_PATTERN`, lower-cased and with
diacritics folded, as FTS5's `unicode61` does (`café` finds `cafe`)."""
_PG_BM25_COLUMNS: Final[str] = (
    f"chunk_id, (heading::{_PG_SEARCH_WORDS}), (path::{_PG_SEARCH_WORDS}),"
    f" (body::{_PG_SEARCH_WORDS}), (identifiers::pdb.whitespace)"
)
"""The BM25 index's fields: the key first, then FTS5's four columns. `identifiers` holds the words
`identifier_tokens` already cut and case-folded: whitespace separates them."""
