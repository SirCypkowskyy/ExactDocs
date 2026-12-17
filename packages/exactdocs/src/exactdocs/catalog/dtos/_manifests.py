"""Manifests: their states, the active and default ones, instruction files, cleanup."""

from typing import Self

from pydantic import (
    Field,
    model_validator,
)

from exactdocs.catalog.constants import (
    DEFAULT_GRACE_SECONDS,
)
from exactdocs.catalog.dtos._base import Dto
from exactdocs.catalog.errors import ManifestState
from exactdocs.catalog.models import (
    GarbageCollected,
    HostKind,
)


class DiscardPendingManifestsCommand(Dto):
    """Discard the pending manifests that match every filter given; at least one is required.

    Never discard "all": another import may sit between storing and activating its manifest.
    At startup, before any import runs, `older_than_seconds=0` clears what a crash left behind.
    """

    manifest_id: str | None = None
    """Only this manifest."""
    library: str | None = Field(default=None)
    """`/owner/repo`, any letter case."""
    older_than_seconds: int | None = Field(default=None, ge=0)
    """Only manifests stored more than this many seconds ago."""

    @model_validator(mode="after")
    def _has_a_filter(self) -> Self:
        """Refuse a command without any filter.

        Returns:
            The command unchanged.

        Raises:
            ValueError: No filter is given.
        """
        if self.manifest_id is None and self.library is None and self.older_than_seconds is None:
            message = "give a manifest_id, a library or older_than_seconds"
            raise ValueError(message)
        return self


class DiscardedManifests(Dto):
    """How many pending manifests were deleted."""

    count: int
    """Pending manifests deleted."""


class CollectGarbageCommand(Dto):
    """Collect manifests superseded more than `grace_seconds` ago and the contents left unused."""

    grace_seconds: int = Field(default=DEFAULT_GRACE_SECONDS, ge=0)
    """Keep manifests superseded more recently than this many seconds."""


class CollectionResult(Dto):
    """What a garbage collection deleted."""

    manifests: int
    """Manifests deleted."""
    contents: int
    """Article texts deleted."""
    images: int = 0
    """Stored images deleted."""

    @classmethod
    def from_model(cls, collected: GarbageCollected) -> Self:
        """Map the domain value object.

        Args:
            collected: What the collection removed.

        Returns:
            The counts at the boundary.
        """
        return cls(
            manifests=collected.manifests, contents=collected.contents, images=collected.images
        )


class GetManifestStatesQuery(Dto):
    """Ask for the state of manifests by ID."""

    manifest_ids: list[str]
    """The manifests asked about."""


class GetActiveManifestQuery(Dto):
    """Ask which manifest serves a version (the library's default one without a ref)."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = None
    """Exact imported ref; null: the default version."""


class ActiveManifest(Dto):
    """The manifest serving a version, or ``None`` while it has none."""

    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The version's ref."""
    commit_sha: str
    """The commit of the manifest, else of the version."""
    manifest_id: str | None
    """The active manifest; null while the version has none."""


class DefaultManifest(Dto):
    """A library's default version and the manifest serving it, with where its source lives."""

    library: str
    """Library ID, `/owner/repo`."""
    ref: str
    """The default version's ref."""
    commit_sha: str
    """The commit of the manifest."""
    manifest_id: str
    """The manifest serving it."""
    source_url: str
    """The repository's URL."""
    host: HostKind
    """What kind of server hosts the repository."""


class DefaultManifests(Dto):
    """The default versions that have an active manifest, by library ID."""

    manifests: list[DefaultManifest]
    """One per library, sorted by library ID."""


class GetInstructionFilesQuery(Dto):
    """Ask for the instruction files kept with one manifest."""

    manifest_id: str = Field(min_length=1)
    """The manifest (any state)."""


class InstructionFileOut(Dto):
    """An instruction file kept with a manifest; untrusted repository text."""

    path: str
    """Repository-relative."""
    content: str = Field(repr=False)
    """Its text."""


class InstructionFiles(Dto):
    """The instruction files kept with a manifest, by path; none for an unknown manifest."""

    files: list[InstructionFileOut]
    """Sorted by path."""


class ManifestStates(Dto):
    """Manifest state by ID; IDs the catalog does not know are left out."""

    states: dict[str, ManifestState]
    """The state of each manifest found."""
