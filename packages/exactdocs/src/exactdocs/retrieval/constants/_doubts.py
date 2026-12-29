"""What a search says of doubtful results, and what it leaves out (#1198, #1199, #1202)."""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

RESULT_SPARES: Final[int] = 5
"""Chunks a search ranks beyond its limit, to take the places of the bare headings and repeated
texts it leaves out (#1202). When more are left out, it ranks once more, as deep as
``PATH_PREFIX_POOL``."""
ATX_HEADING: Final[re.Pattern[str]] = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
"""The start of a heading line (``## Title``), not ``#1234``, a comment in indented code
or ``#`` and a non-breaking space, which Markdown reads as text."""
MAX_MISSING_WORDS: Final[int] = 10
"""Most words a search names as held by none of its results (#1199)."""
MAX_RELATED_LIBRARIES: Final[int] = 5
"""Most libraries of the same repository a doubtful search names (#1199)."""
MAX_LISTED_LIBRARY_COUNTS: Final[int] = 10
"""Most libraries ``search_all_docs`` lists with their count, and most it names as without
vectors (#1198): on an instance with hundreds of libraries a common word matches nearly all."""
WORD_ENDINGS: Final[tuple[str, ...]] = ("ing", "es", "ed", "s")
"""English endings cut before two words are compared (#1199), longest first."""
FINAL_VOWELS: Final[tuple[str, ...]] = ("e", "i", "y")
"""Last letters an ending changes or drops (``cache`` and ``caching``, ``policy`` and ``policies``),
cut after it."""
UNSPACED_SCRIPT: Final[re.Pattern[str]] = re.compile(
    r"[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff"
    r"\U00020000-\U0003ffff]"
)
"""A letter of a script that writes words without spaces, or joins particles to them (Thai, Lao,
Burmese, Khmer, Japanese, Chinese, Korean): a run of them is no word to look for in the results."""
MIN_WORD_STEM: Final[int] = 3
"""Fewest characters a word keeps when an ending is cut."""
COMMON_WORDS: Final[frozenset[str]] = frozenset(
    [
        "a",
        "about",
        "after",
        "ain",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "are",
        "aren",
        "as",
        "at",
        "be",
        "because",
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
        "couldn",
        "d",
        "did",
        "didn",
        "difference",
        "different",
        "do",
        "does",
        "doesn",
        "doing",
        "don",
        "done",
        "during",
        "e.g",
        "each",
        "else",
        "etc",
        "every",
        "for",
        "from",
        "get",
        "gets",
        "give",
        "had",
        "hadn",
        "has",
        "hasn",
        "have",
        "haven",
        "here",
        "how",
        "i",
        "i.e",
        "if",
        "in",
        "instead",
        "into",
        "is",
        "isn",
        "it",
        "its",
        "just",
        "let",
        "like",
        "ll",
        "m",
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
        "re",
        "s",
        "same",
        "see",
        "should",
        "shouldn",
        "show",
        "so",
        "some",
        "still",
        "such",
        "t",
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
        "through",
        "to",
        "too",
        "until",
        "up",
        "us",
        "use",
        "used",
        "uses",
        "using",
        "ve",
        "very",
        "via",
        "vs",
        "want",
        "was",
        "wasn",
        "way",
        "we",
        "were",
        "weren",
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
        "won",
        "work",
        "works",
        "would",
        "wouldn",
        "you",
        "your",
    ]
)
"""English words a question is made of, and the halves of its contractions (``doesn't``): not named
as missing from the results (#1199)."""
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
