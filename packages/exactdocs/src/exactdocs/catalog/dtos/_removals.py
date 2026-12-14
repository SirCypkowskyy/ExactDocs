"""Removing a version or a library, and undoing a library's creation."""

from pydantic import (
    Field,
)

from exactdocs.catalog.dtos._base import Dto


class DiscardLibraryCommand(Dto):
    """Undo ``CreateLibrary`` for a library that has no versions."""

    id: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""


class RemoveVersionCommand(Dto):
    """Remove one version of a library, with every manifest it ever had."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The exact ref to remove."""


class RemoveLibraryCommand(Dto):
    """Remove a library, all its versions and every manifest."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""


class Removal(Dto):
    """What a removal took out of the catalog.

    `manifest_ids` lets other domains drop what they hold under those IDs. `default_ref` is the
    version `/owner/repo` means after the removal (`None`: the library has no version left; always
    `None` after `RemoveLibrary`).
    """

    library: str
    """Library ID, `/owner/repo`."""
    ref: str | None
    """The version removed; null when the whole library was."""
    manifest_ids: list[str]
    """Every manifest removed, in any state."""
    default_ref: str | None
    """The default version now; null when none is left."""
