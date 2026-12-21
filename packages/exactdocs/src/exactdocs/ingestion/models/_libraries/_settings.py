"""What an edit of a library's settings asks of its versions."""

from enum import StrEnum


class SettingsChange(StrEnum):
    """What an edit of a library's settings asks of its versions; each does what follows it too.

    ``PATHS`` re-imports with the new chunking and tag rules, ``CHUNKING`` re-tags as well.
    """

    PATHS = "paths"
    """The selection changed: every version is fetched again at its commit and re-imported."""
    CHUNKING = "chunking"
    """The chunking changed: every version is re-chunked from what is stored, nothing fetched."""
    TAGS = "tags"
    """Only tag rules changed: every version is re-tagged from what is stored, nothing fetched."""

    @property
    def reach(self) -> int:
        """How much it redoes: a change of greater reach does all that one of smaller reach does."""
        return {SettingsChange.TAGS: 1, SettingsChange.CHUNKING: 2, SettingsChange.PATHS: 3}[self]
