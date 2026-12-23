"""Bound the text a conversion writes again from one place in the source."""

from dataclasses import dataclass, field

from exactdocs.ingestion.constants._restructuredtext import _MAX_REPEATED


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class Repeats:
    """What a conversion has left to repeat (a title, a URL, an attribute), and its notes."""

    notes: list[str] = field(default_factory=list)
    """What was not converted (an include that could not be read), in order."""
    budget: int = _MAX_REPEATED
    """How many more characters the article may get from text defined once and used again."""

    def spend(self, length: int, what: str) -> bool:
        """Take repeated text off the budget, or note that it no longer fits.

        Args:
            length: The text's length in characters.
            what: What repeats, for the note (``cross references``).

        Returns:
            Whether the text may be written.
        """
        if length > self.budget:
            note = f"{what} past {_MAX_REPEATED} characters"
            if note not in self.notes:
                self.notes.append(note)
            return False
        self.budget -= length
        return True
