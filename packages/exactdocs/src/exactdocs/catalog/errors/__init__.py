"""Errors of ``exactdocs.catalog``: each one names what was asked for and why it failed."""

from exactdocs.catalog.errors._articles import (
    ArticleNotFoundError,
    ConflictingContentError,
    DuplicateArticlePathError,
    InvalidArticlePathError,
    InvalidBlobShaError,
    InvalidInstructionFileError,
    StoredContentOutdatedError,
)
from exactdocs.catalog.errors._images import (
    AssetNotFoundError,
    ConflictingImageError,
    InvalidImageTypeError,
    InvalidLogoError,
    LogoNotFoundError,
)
from exactdocs.catalog.errors._libraries import (
    InvalidLibraryIdError,
    InvalidSettingsError,
    LibraryAccessDeniedError,
    LibraryAlreadyExistsError,
    LibraryCreationDeniedError,
    LibraryNotEmptyError,
    LibraryNotFoundError,
)
from exactdocs.catalog.errors._manifests import (
    ManifestNotFoundError,
    ManifestNotPendingError,
    ManifestOutdatedError,
    ManifestState,
)
from exactdocs.catalog.errors._renames import (
    DuplicateRenameError,
    InvalidSimilarityError,
    RenameLinkMismatchError,
    SelfRenameError,
)
from exactdocs.catalog.errors._tags import InvalidManualTagsError, InvalidTagFilterError
from exactdocs.catalog.errors._versions import (
    AmbiguousCommitError,
    DuplicateVersionRefError,
    InvalidCommitShaError,
    InvalidImportTimeError,
    InvalidVersionRefError,
    VersionNotFoundError,
)

__all__ = [
    "AmbiguousCommitError",
    "ArticleNotFoundError",
    "AssetNotFoundError",
    "ConflictingContentError",
    "ConflictingImageError",
    "DuplicateArticlePathError",
    "DuplicateRenameError",
    "DuplicateVersionRefError",
    "InvalidArticlePathError",
    "InvalidBlobShaError",
    "InvalidCommitShaError",
    "InvalidImageTypeError",
    "InvalidImportTimeError",
    "InvalidInstructionFileError",
    "InvalidLibraryIdError",
    "InvalidLogoError",
    "InvalidManualTagsError",
    "InvalidSettingsError",
    "InvalidSimilarityError",
    "InvalidTagFilterError",
    "InvalidVersionRefError",
    "LibraryAccessDeniedError",
    "LibraryAlreadyExistsError",
    "LibraryCreationDeniedError",
    "LibraryNotEmptyError",
    "LibraryNotFoundError",
    "LogoNotFoundError",
    "ManifestNotFoundError",
    "ManifestNotPendingError",
    "ManifestOutdatedError",
    "ManifestState",
    "RenameLinkMismatchError",
    "SelfRenameError",
    "StoredContentOutdatedError",
    "VersionNotFoundError",
]
