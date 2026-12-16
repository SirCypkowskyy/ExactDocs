"""The phrases a query quotes (#695) and whether a section holds them."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.models._index._terms import phrase_words, quoted_phrases


def _spaced(words: Sequence[str]) -> str:
    """Write words with a space before, between and after them, for a containment test.

    Words never hold a space, so a phrase's spaced words stand in a text's exactly when the
    phrase's words stand in the text's next to each other, in order.

    Args:
        words: Words (``phrase_words``).

    Returns:
        The spaced text.
    """
    return f" {' '.join(words)} "


@dataclass(frozen=True, slots=True, kw_only=True)
class QuotedPhrases:
    """The phrases a query quotes (#695), each cut into words once per query (``phrase_words``).

    A section holds them when every phrase stands, its words next to each other and in order, in
    one of the parts a reader sees, each on its own (a phrase never runs from the heading into
    the text), as the full-text indexes match them: the section's own heading, its ancestor
    headings (``Guide / Install``) and its text. Checking a section costs one pass over its text.
    """

    texts: tuple[str, ...] = ()
    """The phrases as typed (``quoted_phrases``), in order."""
    words: tuple[str, ...] = ()
    """Each phrase's words, spaced for a containment test (``_spaced``), in the same order."""

    @classmethod
    def of(cls, query: str) -> Self:
        """Read the phrases a query quotes.

        Args:
            query: The query text.

        Returns:
            Its phrases; none (false) when it quotes none.
        """
        texts = quoted_phrases(query)
        return cls(texts=texts, words=tuple(_spaced(phrase_words(t)) for t in texts))

    def __bool__(self) -> bool:
        """Tell whether the query quotes any phrase.

        Returns:
            True when it does.
        """
        return bool(self.words)

    def held_by(self, heading_path: Sequence[str], content: str) -> bool:
        """Tell whether a section holds every phrase, each in its heading, ancestors or text.

        Args:
            heading_path: The section's headings, outermost first.
            content: The section's text.

        Returns:
            True when every phrase stands in one of the parts (always, for no phrase).
        """
        if not self.words:
            return True
        parts = [
            _spaced(phrase_words(heading_path[-1] if heading_path else "")),
            _spaced(phrase_words(" / ".join(heading_path[:-1]))),
            _spaced(phrase_words(content)),
        ]
        return all(any(phrase in part for part in parts) for phrase in self.words)
