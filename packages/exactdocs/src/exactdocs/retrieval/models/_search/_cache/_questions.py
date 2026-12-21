"""A question as the agentic answer cache compares it: its terms, its guards, its embedding."""

import math
import re
from collections.abc import Sequence
from typing import Literal

from exactdocs.retrieval.constants._cache import (
    _PLURALS,
    _SHORTEST_PLURAL,
    _UNFOLDED_S_ENDINGS,
    _UNFOLDED_WORDS,
    QUESTION_ARTICLES,
    QUESTION_DIRECTIONS,
    QUESTION_INFINITIVE,
    QUESTION_NEGATIONS,
    QUESTION_NUMBER,
    QUESTION_POLARITY_WORDS,
    QUESTION_STOP_WORDS,
    QUESTION_SYMBOL_SPELLINGS,
    QUESTION_SYMBOLS,
    QUESTION_WORDS,
)
from exactdocs.retrieval.models._index import QuotedPhrases
from exactdocs.retrieval.models._search._hyde import normalized_query


def _folded(word: str) -> str:
    """Fold a word's plural ending, and nothing else.

    The fold is minimal on purpose: a wrong fold serves a wrong answer ("meaning" read as
    "mean"), a missing one only costs a miss.

    Args:
        word: A case-folded word.

    Returns:
        The word with its plural ending folded (``_PLURALS``, from ``_SHORTEST_PLURAL`` letters,
        never after ``_UNFOLDED_S_ENDINGS``); ``_UNFOLDED_WORDS`` stay as they are.
    """
    if word in _UNFOLDED_WORDS or len(word) < _SHORTEST_PLURAL:
        return word
    if word.endswith(_UNFOLDED_S_ENDINGS):
        return word
    for suffix, replacement in _PLURALS:
        if word.endswith(suffix):
            return word[: -len(suffix)] + replacement
    return word


def _question_text(query: str) -> str:
    """Normalize a question, write its symbols the ASCII way and spell its negations out.

    Args:
        query: The question, as the caller sent it.

    Returns:
        ``normalized_query`` with ``QUESTION_SYMBOL_SPELLINGS`` applied, ``can't`` and
        ``cannot`` written as ``can not`` and every other ``n't`` as `` not``.
    """
    text = normalized_query(query).replace("\u2019", "'")
    for symbol, spelling in QUESTION_SYMBOL_SPELLINGS.items():
        text = text.replace(symbol, spelling)
    text = re.sub(r"\bcan'?t\b|\bcannot\b", "can not", text)
    text = re.sub(r"\bwon't\b", "will not", text)
    return re.sub(r"(\w)n't\b", r"\1 not", text)


type _Token = tuple[str, Literal["number", "word", "symbol"]]
"""A token of a question and its kind."""


def _question_tokens(query: str) -> list[_Token]:
    """Split a question into its tokens, in order: numbers, words and symbols.

    Args:
        query: The question, as the caller sent it.

    Returns:
        Each token and its kind. A number (``QUESTION_NUMBER``) keeps its operator, its sign and
        a trailing ``+``, without a ``v``; a word is a run of letters and digits (``_`` splits)
        with a trailing ``+`` kept (``c++``), each of ``QUESTION_NEGATIONS`` read as ``not``; a
        symbol is a run of ``QUESTION_SYMBOLS``, except a ``!`` that ends a sentence.
    """
    text = _question_text(query)
    tokens: list[_Token] = []
    pattern = rf"{QUESTION_NUMBER}|[^\W_]+\+*|{QUESTION_SYMBOLS}"
    for match in re.finditer(pattern, text):
        found = match.group(0)
        if match.group(3) is not None:
            number = (match.group(1) or "") + match.group(2) + match.group(3) + match.group(4)
            tokens.append((number, "number"))
        elif found[0].isalnum():
            tokens.append(("not" if found in QUESTION_NEGATIONS else found, "word"))
        elif set(found) == {"!"} and (match.end() == len(text) or text[match.end()].isspace()):
            continue  # an exclamation mark, not "not"
        else:
            tokens.append((found, "symbol"))
    return tokens


def _is_name(tokens: Sequence[_Token], at: int) -> bool:
    """Say whether ``a`` or ``i`` is a name here: next to a symbol or a direction word.

    Args:
        tokens: The question's tokens.
        at: The position of the letter.

    Returns:
        True when the token before or after it is a symbol or one of ``QUESTION_DIRECTIONS``.
    """
    neighbours = [tokens[k] for k in (at - 1, at + 1) if 0 <= k < len(tokens)]
    return any(kind == "symbol" or text in QUESTION_DIRECTIONS for text, kind in neighbours)


def question_terms(query: str) -> tuple[str, ...]:
    """Split a question into its content terms, in order: what a re-asked question repeats.

    Order is part of a question ("replace requests with httpx" is not "replace httpx with
    requests", "from v1 to v2" is not "to v1 from v2"), so the terms are compared as a sequence.

    Args:
        query: The question, as the caller sent it.

    Returns:
        Its words without ``QUESTION_STOP_WORDS`` and polarity words (those are guards), each
        folded (``_folded``), and its numbers and symbols, in their places. ``to`` after
        filler, a question word, a negation or nothing is the infinitive and left out ("how to
        configure"); ``a`` and ``i`` are kept only as names (``_is_name``).
    """
    tokens = _question_tokens(query)
    terms: list[str] = []
    previous = ""
    for at, (token, kind) in enumerate(tokens):
        if kind == "number":
            terms.append(f"#{token}")
        elif kind == "symbol":
            terms.append(token)
        elif token in QUESTION_ARTICLES:
            if _is_name(tokens, at):
                terms.append(token)
        elif token == QUESTION_INFINITIVE and (
            not previous
            or previous in QUESTION_STOP_WORDS
            or previous in QUESTION_WORDS
            or previous in QUESTION_POLARITY_WORDS
        ):
            pass
        elif token not in QUESTION_STOP_WORDS and token not in QUESTION_POLARITY_WORDS:
            terms.append(_folded(token))
        previous = token
    return tuple(terms)


def question_guards(query: str) -> tuple[str, ...]:
    """Name what two questions must share exactly: numbers, versions, negations and phrases.

    A quoted phrase (#695) narrows what the agent may pick (``QuotedPhrases``), so a question
    with one never shares an answer with one without it or with another phrase; quotes leave
    ``question_terms`` as they are.

    Args:
        query: The question, as the caller sent it.

    Returns:
        Its numbers and versions in order, sign included, its words with a digit (``python3``,
        ``e42``) in order, then its ``QUESTION_POLARITY_WORDS`` sorted (a re-ask may move
        them); repeated ones kept; then its quoted phrases' words, each in quotes, sorted.
    """
    tokens = _question_tokens(query)
    numbers = [t for t, kind in tokens if kind == "number"]
    digits = [t for t, kind in tokens if kind == "word" and any(c.isdigit() for c in t)]
    polarity = sorted(t for t, kind in tokens if kind == "word" and t in QUESTION_POLARITY_WORDS)
    phrases = sorted({f'"{words.strip()}"' for words in QuotedPhrases.of(query).words})
    return (*numbers, *digits, *polarity, *phrases)


def dense_similarity(first: Sequence[float], second: Sequence[float]) -> float:
    """Compare two questions by their embeddings: their cosine, never below 0.

    Args:
        first: One question's embedding.
        second: The other's, of the same space.

    Returns:
        0 to 1; 0 for vectors of different lengths or a zero vector.
    """
    if len(first) != len(second):
        return 0.0
    dot = sum(a * b for a, b in zip(first, second, strict=True))
    norms = math.sqrt(sum(a * a for a in first)) * math.sqrt(sum(b * b for b in second))
    return max(0.0, min(1.0, dot / norms)) if norms else 0.0
