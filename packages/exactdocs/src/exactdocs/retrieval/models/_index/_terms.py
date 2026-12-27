"""The terms a text is indexed and matched by: identifier parts, quoted phrases, highlights."""

import re
import unicodedata
from collections.abc import Collection, Iterable
from itertools import groupby

from exactdocs.retrieval.constants._doubts import COMMON_WORDS, MIN_WORD_STEM, WORD_ENDINGS
from exactdocs.retrieval.constants._queries import (
    _WORD,
    DOTTED_I_FOLDED,
    PHRASE_OTHER_CHARACTER,
    PHRASE_WORD,
    QUOTED_PHRASE,
)


def _is_mark(char: str) -> bool:
    """Tell whether a character is a combining mark.

    Args:
        char: One character.

    Returns:
        True for a Unicode mark (category M).
    """
    return unicodedata.category(char).startswith("M")


def _is_segment_char(char: str) -> bool:
    """Tell whether a character belongs inside a word part.

    Args:
        char: One character.

    Returns:
        True for a letter, a digit or a combining mark.
    """
    return char.isalnum() or _is_mark(char)


def _is_word_char(char: str) -> bool:
    """Tell whether a character belongs inside a word.

    Args:
        char: One character.

    Returns:
        True for a word part's characters and ``_``, ``.`` and ``-``.
    """
    return _is_segment_char(char) or char in "_.-"


def identifier_tokens(text: str) -> str:
    """Text for the extra indexed column: every word whole, plus its parts when it has several.

    `retryPolicy` -> `retrypolicy retry policy`, `--dry-run` -> `--dry-run dry run`. Apply it
    once to chunk text when indexing and to the query when searching, so both sides see the same
    tokens. Parts split on `_`, `-`, `.`, case changes (`HTTPServer` -> `http server`) and
    letter/digit changes (`base64` -> `base 64`). Output is NFC-normalized and casefolded
    (`Straße` and `STRASSE` agree); combining marks stay inside their word. Leading dots and
    trailing dots/dashes are stripped from the whole (`.env` -> `env`), leading dashes are kept.

    Contract for the search adapters:

    - The column must be tokenized so that `-`, `_` and `.` stay inside a token: FTS5
      `tokenize="unicode61 tokenchars '-_.'"`; `pg_search`'s `_PG_SEARCH_PATTERN` matches.
      With the default `unicode61` the whole tokens (`max_retries`, `--dry-run`) are lost.
    - Query tokens are alternatives: `split()` the result and OR / rank them. Do not match them
      as one phrase or AND them, or a query `retryPolicy` misses prose that says `retry policy`.

    Args:
        text: Chunk text or a query.

    Returns:
        The tokens, separated by spaces.
    """
    tokens: list[str] = []
    for is_word, run in groupby(unicodedata.normalize("NFC", text), _is_word_char):
        if not is_word:
            continue
        candidate = "".join(run)
        whole = candidate.lstrip(".").rstrip(".-").casefold()
        parts = [
            part.casefold()
            for is_segment, segment in groupby(candidate, _is_segment_char)
            if is_segment
            for part in _split_case("".join(segment))
        ]
        if parts:
            tokens.append(whole)
            tokens.extend(parts if len(parts) > 1 or parts[0] != whole else [])
    return " ".join(tokens)


def _split_case(segment: str) -> list[str]:
    """Split one alphanumeric run at lower->Upper, ACRONYMWord and letter<->digit boundaries.

    Args:
        segment: One run of letters, digits and marks.

    Returns:
        Its parts, in order.
    """
    parts: list[str] = []
    start = 0
    for i in range(1, len(segment)):
        prev, cur = segment[i - 1], segment[i]
        after = segment[i + 1] if i + 1 < len(segment) else ""
        if not _is_mark(cur) and (
            prev.isdigit() != cur.isdigit()
            or (cur.isupper() and (not prev.isupper() or after.islower()))
        ):
            parts.append(segment[start:i])
            start = i
    parts.append(segment[start:])
    return parts


def search_terms(query: str) -> list[str]:
    """Return the distinct alternatives a query is matched by: each word whole and by its parts.

    Args:
        query: The query text.

    Returns:
        The terms, in order.
    """
    return list(dict.fromkeys(identifier_tokens(query).split()))


def _stem(term: str) -> str:
    """Cut a common English ending, so ``deploying`` and ``deploys`` compare equal.

    Args:
        term: A term, casefolded.

    Returns:
        The term without its ending, or as it was when too little would be left.
    """
    for ending in WORD_ENDINGS:
        if term.endswith(ending) and len(term) - len(ending) >= MIN_WORD_STEM:
            return term[: -len(ending)]
    return term


def missing_words(query: str, texts: Iterable[str]) -> tuple[str, ...]:
    """Return the words of a query that none of the texts holds (#1199).

    A word is there when a text holds it whole or holds all its parts (``retryPolicy`` in a text
    that says ``retry policy``), whatever its English ending. Common English words
    (``COMMON_WORDS``) are never missing.

    Args:
        query: The query text.
        texts: The results' headings and contents.

    Returns:
        The distinct words as typed, in order.
    """
    held = {_stem(term) for text in texts for term in identifier_tokens(text).split()}
    missing: dict[str, str] = {}
    for run in phrase_runs(query):
        whole, *parts = identifier_tokens(run).split() or [""]
        if not whole or whole in COMMON_WORDS or _stem(whole) in held:
            continue
        if parts and all(_stem(part) in held for part in parts):
            continue
        missing.setdefault(whole, run.strip("_.-") or run)
    return tuple(missing.values())


def phrase_runs(text: str) -> tuple[str, ...]:
    """Return the runs of word characters of a text as typed: what ``phrase_words`` reads.

    A run is a stretch of letters, digits, marks and ``-_.``, NFC-normalized, that holds a
    letter or a digit (``--`` is none). One regular expression cuts the text (linear in its
    length); the combining marks it holds, if any, join that expression's word characters.

    Args:
        text: A phrase, a heading or a chunk's text.

    Returns:
        The runs, in order, with their letter case and punctuation.
    """
    text = unicodedata.normalize("NFC", text)
    marks = "".join(c for c in set(PHRASE_OTHER_CHARACTER.findall(text)) if _is_mark(c))
    cut = re.compile(rf"[\w.\-{re.escape(marks)}]+") if marks else PHRASE_WORD
    return tuple(run for run in cut.findall(text) if run.strip("_.-"))


def phrase_words(text: str) -> tuple[str, ...]:
    """Return the words of a text as a quoted phrase is matched by: whole, never by their parts.

    A word is a run of letters, digits, marks and ``-_.`` (``phrase_runs``), casefolded (the
    dotted capital ``İ`` as a plain ``i``, as the database indexes lowercase it), without
    its leading dots and trailing dots or dashes (``large.`` and ``large...`` are ``large``,
    ``.env`` is ``env``), as ``identifier_tokens`` writes it whole. Its parts (``retry`` and
    ``policy`` of ``retry_policy``) are left out: they would make words that are not next to
    each other look adjacent.

    Args:
        text: A phrase, a heading or a chunk's text.

    Returns:
        The words, in order.
    """
    return tuple(
        run.lstrip(".").rstrip(".-").casefold().replace(DOTTED_I_FOLDED, "i")
        for run in phrase_runs(text)
    )


def quoted_phrases(query: str) -> tuple[str, ...]:
    """Return the phrases a query quotes: what stands between each pair of quotes (#695).

    Straight double quotes (``"too large"``) or curly ones (``“too large”``, as a word processor
    or a chat window types them) pair from the left; one that is never closed is a plain
    character (and, like any punctuation, no part of a term). Only a phrase of two words or more
    (``phrase_words``) is one: a quoted single word (``"repository_too_large"``) is that word,
    matched as if unquoted. A phrase only narrows what matches: the query's terms
    (``search_terms``) are the same with or without the quotes, and rank the matches as they
    always do.

    Args:
        query: The query text.

    Returns:
        The distinct phrases, as typed (stripped), in order; empty when there is none.
    """
    found = ((m.group(1) or m.group(2) or "").strip() for m in QUOTED_PHRASE.finditer(query))
    return tuple(dict.fromkeys(p for p in found if len(phrase_words(p)) > 1))


def highlights(text: str, terms: Collection[str]) -> tuple[tuple[int, int], ...]:
    """Return ``[start, end)`` offsets of the words of ``text`` that match any of ``terms``.

    A word matches when one of its `identifier_tokens` is a term, so `retryPolicy` is marked for
    the query `retry`. Every search engine marks its snippets with this, so they agree.

    Args:
        text: A snippet.
        terms: The query's terms (``search_terms``).

    Returns:
        The spans, in order.
    """
    wanted = set(terms)
    spans = []
    for match in _WORD.finditer(text):
        if wanted & set(identifier_tokens(match.group()).split()):
            word = match.group()
            start = match.start() + len(word) - len(word.lstrip("."))
            spans.append((start, match.end() - (len(word) - len(word.rstrip(".-")))))
    return tuple(spans)
