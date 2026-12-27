"""What a search says of doubtful results, and what it leaves out (#1198, #1199, #1202)."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

RESULT_SPARES: Final[int] = 5
"""Chunks a search ranks beyond its limit, to take the places of the bare headings and repeated
texts it leaves out (#1202)."""
MAX_MISSING_WORDS: Final[int] = 10
"""Most words a search names as held by none of its results (#1199)."""
MAX_RELATED_LIBRARIES: Final[int] = 5
"""Most libraries of the same repository a doubtful search names (#1199)."""
MAX_LISTED_LIBRARY_COUNTS: Final[int] = 10
"""Most libraries ``search_all_docs`` lists with their count, and most it names as without
vectors (#1198): on an instance with hundreds of libraries a common word matches nearly all."""
WORD_ENDINGS: Final[tuple[str, ...]] = ("ing", "ies", "es", "ed", "s")
"""English endings cut before two words are compared (#1199), longest first."""
MIN_WORD_STEM: Final[int] = 3
"""Fewest characters a word keeps when an ending is cut."""
COMMON_WORDS: Final[frozenset[str]] = frozenset(
    [
        "a",
        "about",
        "after",
        "all",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "before",
        "being",
        "best",
        "between",
        "both",
        "but",
        "by",
        "can",
        "cannot",
        "could",
        "did",
        "difference",
        "different",
        "do",
        "does",
        "doing",
        "done",
        "each",
        "else",
        "for",
        "from",
        "get",
        "gets",
        "give",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "instead",
        "into",
        "is",
        "it",
        "its",
        "just",
        "let",
        "like",
        "make",
        "makes",
        "many",
        "may",
        "me",
        "more",
        "most",
        "much",
        "must",
        "my",
        "need",
        "needed",
        "needs",
        "new",
        "no",
        "not",
        "of",
        "off",
        "on",
        "one",
        "only",
        "or",
        "other",
        "our",
        "out",
        "over",
        "please",
        "same",
        "see",
        "should",
        "show",
        "so",
        "some",
        "still",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "too",
        "up",
        "us",
        "use",
        "used",
        "uses",
        "using",
        "via",
        "vs",
        "want",
        "was",
        "way",
        "we",
        "were",
        "what",
        "when",
        "where",
        "whether",
        "which",
        "while",
        "who",
        "why",
        "will",
        "with",
        "within",
        "without",
        "work",
        "works",
        "would",
        "you",
        "your",
    ]
)
"""English words a question is made of: not named as missing from the results (#1199)."""
FALLBACK_NOTES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "embedding_in_progress": (
            "This version is not embedded yet: full-text search answered alone and may miss "
            "passages worded differently. Search with the words the docs would use."
        ),
        "embedding_unavailable": (
            "The embedding model did not answer: full-text search answered alone and may miss "
            "passages worded differently. The same search may do better later."
        ),
    }
)
"""What a fallback means for the results, by ``FallbackReason``, in a search's text (#1199)."""
