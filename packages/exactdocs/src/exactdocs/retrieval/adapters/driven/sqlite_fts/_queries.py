"""FTS5 queries: a query's terms, and its quoted phrases."""

from collections.abc import Iterable, Sequence

from exactdocs.retrieval.constants._indexes._sqlite import (
    PREFIX_MIN,
)
from exactdocs.retrieval.models import (
    phrase_runs,
    phrase_words,
)


def fts_match(terms: Iterable[str]) -> str | None:
    """FTS5 query: every term as a quoted string, and as a prefix too when it is long, OR-ed.

    Terms (``search_terms``) only hold letters, digits, marks and ``-_.``, so they are quoted for
    good measure and nothing a user typed can reach FTS5's query syntax (`NEAR`, `"`, `(`,
    `col:`); the only operator is the prefix ``*`` this function adds after a term of
    ``PREFIX_MIN`` characters or more (#732). A term matching whole counts twice, as a word and as
    a prefix. SQLite's index and libSQL's match the same way.

    Args:
        terms: The query's terms.

    Returns:
        The FTS5 query, or ``None`` when there is no term.
    """
    parts = []
    for term in terms:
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


def phrase_match(match: str, phrases: Sequence[str]) -> str | None:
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
