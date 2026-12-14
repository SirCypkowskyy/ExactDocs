"""Images of a version and a library's logo."""

from typing import Literal

from pydantic import (
    Field,
    field_validator,
)

from exactdocs.catalog.constants import (
    MAX_LOGO_BYTES,
)
from exactdocs.catalog.dtos._base import Dto
from exactdocs_kernel import (
    MAX_PATH,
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
