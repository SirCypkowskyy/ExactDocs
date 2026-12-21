"""Files git saw renamed between two versions, and how the renames of a branch chain up."""

from dataclasses import dataclass

from exactdocs.ingestion.constants import (
    MAX_SIMILARITY,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class GitRename:
    """A file git sees as moved between two commits: ``old_path`` became ``new_path``."""

    old_path: str
    """The path in the older commit."""
    new_path: str
    """The path in the newer commit."""
    similarity: int
    """Percent of the content kept (100: moved unchanged); git reports renames from 50."""

    def __post_init__(self) -> None:
        """Refuse a similarity out of range.

        Raises:
            ValueError: ``similarity`` is not a percentage above 0.
        """
        if not 0 < self.similarity <= MAX_SIMILARITY:
            message = f"similarity must be 1..{MAX_SIMILARITY}, not {self.similarity}"
            raise ValueError(message)
