"""The in-memory search index: its format and the term-hash embedding."""

from typing import Final

MEMORY_FORMAT: Final[int] = 1
"""Format version of the in-memory search index."""
TERM_HASH_STOP_WORDS: Final[frozenset[str]] = frozenset(
    {"a", "an", "and", "are", "can", "do", "does", "for", "how", "i", "in", "is", "it", "my"}
    | {"of", "on", "or", "the", "to", "what", "when", "which", "with", "why", "you"}
)
"""Words the term-hash embedding (``HashEmbeddings`` with ``by_terms``) leaves out: a question's
filler would otherwise make every chunk look alike."""
TERM_HASH_BIAS: Final[float] = 0.01
"""The constant first value of a term-hash vector, so a text without terms is not all zeros."""
