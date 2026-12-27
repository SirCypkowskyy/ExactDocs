"""The words of a query that none of its results holds (#1199)."""

from collections.abc import Iterable

from exactdocs.retrieval.constants._doubts import COMMON_WORDS, MIN_WORD_STEM, WORD_ENDINGS
from exactdocs.retrieval.models import identifier_tokens, phrase_runs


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
