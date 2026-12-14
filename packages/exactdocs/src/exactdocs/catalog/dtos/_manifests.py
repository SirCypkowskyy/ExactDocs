"""Manifest states, defaults and cleanup; the assets, logos, titles and instruction files read."""

from typing import Literal, Self

from pydantic import (
    Field,
    field_validator,
    model_validator,
)

from exactdocs.catalog.constants import (
    DEFAULT_GRACE_SECONDS,
    MAX_LOGO_BYTES,
)
from exactdocs.catalog.dtos._base import Dto
from exactdocs.catalog.models import (
    GarbageCollected,
    HostKind,
    ManifestState,
)
from exactdocs_kernel import (
    MAX_PATH,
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


class GetAssetQuery(Dto):
    """Read the image at repository path `path` of a version; no `ref` means the default version."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str | None = None
    """Exact imported ref; null or blank: the default version."""
    path: str = Field(min_length=1, max_length=MAX_PATH)
    """The image's path in the repository."""
    known_blob_shas: list[str] = Field(default=[])
    """Blob SHAs the caller holds; a match answers `unchanged`."""

    @field_validator("ref", mode="before")
    @classmethod
    def _blank_ref_is_none(cls, value: object) -> object:
        """Treat a blank ref as none: the default version.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class Asset(Dto):
    """An image of a version: its bytes and the type sniffed from them when it was imported."""

    blob_sha: str
    """Git blob SHA of the image: its ETag."""
    content_type: str
    """Media type sniffed when it was imported."""
    data: bytes = Field(repr=False)
    """The image's bytes; empty when `unchanged`."""
    unchanged: bool = Field(default=False)
    """The blob is one of `known_blob_shas`; `data` is empty."""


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


class GetArticleTitlesQuery(Dto):
    """Ask for the titles of some articles of one manifest, by path."""

    manifest_id: str = Field(min_length=1)
    """The manifest (any state)."""
    paths: list[str]
    """The article paths."""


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


class ArticleTitles(Dto):
    """Titles by article path; paths the manifest does not have are left out."""

    titles: dict[str, str]
    """The title of each path found."""


class ManifestStates(Dto):
    """Manifest state by ID; IDs the catalog does not know are left out."""

    states: dict[str, ManifestState]
    """The state of each manifest found."""


class LogoIn(Dto):
    """A logo found in an imported version, already checked (raster) or cleaned (SVG)."""

    path: str = Field(min_length=1, max_length=MAX_PATH)
    """The repository path it was read from."""
    content_type: Literal["image/png", "image/jpeg", "image/webp", "image/svg+xml"]
    """Its media type."""
    data: bytes = Field(min_length=1, max_length=MAX_LOGO_BYTES, repr=False)
    """Its bytes."""


class ApplyLogoCommand(Dto):
    """What logo an imported version has; used only if it is the default version (#504)."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The version imported; nothing changes unless it is the default."""
    logo: LogoIn | None = None
    """Its logo; null: it has none, and the library's logo is removed."""


class GetLogoQuery(Dto):
    """Read a library's logo."""

    library: str = Field(min_length=1)
    """Library ID, `/owner/repo`, any letter case."""
    known_digests: list[str] = Field(default=[])
    """Logo versions the caller holds; a match answers `unchanged`."""


class Logo(Dto):
    """A library's logo: its bytes, its type and the version that names them."""

    digest: str
    """Version of the logo (hex digits of its SHA-256): its ETag."""
    content_type: str
    """Media type, one of PNG, JPEG, WebP or SVG."""
    data: bytes = Field(repr=False)
    """The image's bytes; empty when `unchanged`."""
    unchanged: bool = False
    """The logo is one of `known_digests`; `data` is empty."""
