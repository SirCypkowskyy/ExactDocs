"""Removing a version or a library."""

from pydantic import Field

from exactdocs.ingestion.dtos._base import Dto


class RemoveVersionCommand(Dto):
    """Remove one version of a library everywhere and free its content."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The version's ref, as imported (case-sensitive)."""


class RemoveLibraryCommand(Dto):
    """Remove a library, with all its versions, everywhere and free its content."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""


class RemovalResult(Dto):
    """A removal is done for readers when this is returned; the disk is freed by a job."""

    library: str
    """The library ID, `/owner/repo`."""
    ref: str | None
    """The removed version; null when a library was removed."""
    default_version: str | None
    """What `/owner/repo` means now; null when no version is left."""
    collection_job_id: str | None
    """The job that frees the content (`/jobs/{id}`); null if it was not queued."""
