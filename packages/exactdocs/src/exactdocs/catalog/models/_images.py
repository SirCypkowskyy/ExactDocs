"""The images of a version and a library's logo."""

import hashlib
from dataclasses import dataclass, field

from exactdocs.catalog.constants import (
    _OBJECT_ID,
    IMAGE_TYPES,
    LOGO_DIGEST_CHARS,
    LOGO_TYPES,
    MAX_LOGO_BYTES,
)
from exactdocs.catalog.errors import (
    InvalidArticlePathError,
    InvalidBlobShaError,
    InvalidImageTypeError,
    InvalidLogoError,
)
from exactdocs.catalog.models._ids import VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestImage:
    """One image of a manifest: the repository path articles reference, and the blob it holds."""

    path: str
    """Repository path of the image."""
    blob_sha: str
    """Git blob SHA: images with the same blob share one stored copy."""
    content_type: str
    """Media type, one of ``IMAGE_TYPES``."""
    size: int = 0
    """Bytes of the image."""

    def __post_init__(self) -> None:
        """Check the path, the blob SHA and the media type.

        Raises:
            InvalidArticlePathError: An empty, ``.``, ``..`` or ``.git`` segment.
            InvalidBlobShaError: The SHA is not a full lower-case object ID.
            InvalidImageTypeError: The media type is not one of ``IMAGE_TYPES``.
        """
        if not self.path or any(part in {"", ".", ".."} for part in self.path.split("/")):
            raise InvalidArticlePathError(self.path)
        if any(part.lower() == ".git" for part in self.path.split("/")):
            raise InvalidArticlePathError(self.path)
        if not _OBJECT_ID.fullmatch(self.blob_sha):
            raise InvalidBlobShaError(self.blob_sha)
        if self.content_type not in IMAGE_TYPES:
            raise InvalidImageTypeError(self.content_type)


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredImage:
    """An image as a reader gets it (and as it is stored once per blob SHA)."""

    blob_sha: str
    """Git blob SHA of the image."""
    content_type: str
    """Media type, one of ``IMAGE_TYPES``."""
    data: bytes = field(repr=False)
    """The image's bytes."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryLogo:
    """A library's project logo (#504), served from ExactDocs' own origin.

    The importer found it in the library's default version and checked it (raster) or cleaned it
    (SVG) there.
    """

    content_type: str
    """Media type, one of ``LOGO_TYPES``."""
    data: bytes = field(repr=False)
    """The image's bytes, at most ``MAX_LOGO_BYTES``."""
    path: str
    """The repository path it was read from."""
    ref: VersionRef
    """The version it was found in: the default version when it was imported."""

    def __post_init__(self) -> None:
        """Re-check what the importer checked: the type and the size.

        Raises:
            InvalidLogoError: The type is not one of ``LOGO_TYPES``, or the image is empty or
                larger than ``MAX_LOGO_BYTES``.
        """
        if self.content_type not in LOGO_TYPES or not 0 < len(self.data) <= MAX_LOGO_BYTES:
            raise InvalidLogoError(self.content_type, len(self.data))

    @property
    def digest(self) -> str:
        """The first ``LOGO_DIGEST_CHARS`` hex digits of its SHA-256: names exactly these bytes."""
        return hashlib.sha256(self.data).hexdigest()[:LOGO_DIGEST_CHARS]
