"""How an entry's text is cut into the words the ``fts`` index reads."""

import unicodedata
from itertools import groupby

from exactdocs.retrieval.models import (
    IndexEntry,
    identifier_tokens,
)


def _is_word_char(char: str) -> bool:
    """Tell whether a character belongs inside a word (as ``identifier_tokens`` reads words).

    Args:
        char: One character.

    Returns:
        True for a letter, a digit, a combining mark, ``_``, ``.`` and ``-``.
    """
    return char.isalnum() or unicodedata.category(char).startswith("M") or char in "_.-"


def _words(text: str) -> str:
    """Return a text's whole words, as ``identifier_tokens`` writes each one before its parts.

    Args:
        text: A heading, a path or a chunk's text.

    Returns:
        The words, casefolded, separated by spaces (`--dry-run` and `retry_policy` stay whole).
    """
    words: list[str] = []
    for is_word, run in groupby(unicodedata.normalize("NFC", text), _is_word_char):
        if not is_word:
            continue
        whole = "".join(run).lstrip(".").rstrip(".-").casefold()
        if any(char.isalnum() for char in whole):
            words.append(whole)
    return " ".join(words)


def search_columns(entry: IndexEntry) -> tuple[str, str, str, str]:
    """Tokenize an entry's indexed columns: heading, ancestor headings, text, identifiers.

    Args:
        entry: The entry.

    Returns:
        What the ``fts`` index reads from each column (split as SQLite's ``fts_row`` splits a
        chunk).
    """
    headings = entry.heading_path
    full = " / ".join(headings)
    return (
        _words(headings[-1] if headings else ""),
        _words(" / ".join(headings[:-1])),
        _words(entry.content),
        identifier_tokens(f"{full}\n{entry.content}"),
    )
