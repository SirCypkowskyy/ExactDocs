"""The words of a query that none of its results holds (#1199)."""

from collections.abc import Iterable

from exactdocs.retrieval.constants._doubts import (
    COMMON_WORDS,
    FINAL_VOWELS,
    MIN_WORD_STEM,
    UNSPACED_SCRIPT,
    WORD_ENDINGS,
)
from exactdocs.retrieval.models import identifier_tokens, phrase_runs


def _stem(term: str) -> str:
    """Cut a common English ending, so ``caching`` and ``cache`` compare equal.

    Args:
        term: A term, casefolded.

    Returns:
        The term without its ending, final vowel and doubled last letter, each kept when too little
        would be left.
    """
    for endings in (WORD_ENDINGS, FINAL_VOWELS):
        for ending in endings:
            if term.endswith(ending) and len(term) - len(ending) >= MIN_WORD_STEM:
                term = term[: -len(ending)]
                break
    doubled = len(term) > MIN_WORD_STEM and term[-1] == term[-2]  # ``logg`` of ``logging``
    return term[:-1] if doubled else term


def missing_words(query: str, texts: Iterable[str]) -> tuple[str, ...]:
    """Return the words of a query that none of the texts holds (#1199).

    A word is there when a text holds it whole or holds all its parts (``retryPolicy`` in a text
    that says ``retry policy``), whatever its English ending. Common English words
    (``COMMON_WORDS``) are never missing, nor is a run in a script that does not space its words
    (``UNSPACED_SCRIPT``).

    Args:
        query: The query text.
        texts: The results' headings and contents.

    Returns:
        The distinct words as typed, in order.
    """
    runs = {run for text in texts for run in phrase_runs(text)}  # each distinct word split once
    held = {_stem(term) for run in runs for term in identifier_tokens(run).split()}
    missing: dict[str, str] = {}
    for run in phrase_runs(query):
        whole, *parts = identifier_tokens(run).split() or [""]
        if not whole or whole in COMMON_WORDS or _stem(whole) in held:
            continue
        if UNSPACED_SCRIPT.search(run):
            continue
        if parts and all(_stem(part) in held for part in parts):
            continue
        missing.setdefault(whole, run.strip("_.-") or run)
    return tuple(missing.values())
