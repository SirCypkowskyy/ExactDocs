"""Catalog entities and value objects. Pure Python: no frameworks, no I/O."""

from exactdocs.catalog.models._articles import (
    ContentKey,
    ManifestEntry,
    ManifestInstruction,
    StoredArticle,
)
from exactdocs.catalog.models._ids import LibraryId, ManifestId, ParsedId, VersionRef
from exactdocs.catalog.models._images import LibraryLogo, ManifestImage, StoredImage
from exactdocs.catalog.models._libraries import Access, HostKind, Library
from exactdocs.catalog.models._manifests import (
    GarbageCollected,
    Manifest,
    ManifestRename,
    RenameDirection,
)
from exactdocs.catalog.models._paths import close_paths
from exactdocs.catalog.models._settings import ChunkingConfig, LibrarySettings, TagRule
from exactdocs.catalog.models._tags import (
    ImportedTags,
    ManualTag,
    ManualTags,
    TagMatch,
    TagOrigin,
    TagSelection,
    TagSources,
)
from exactdocs.catalog.models._versions import RefKind, Version, VersionOrigin

__all__ = [
    "Access",
    "ChunkingConfig",
    "ContentKey",
    "GarbageCollected",
    "HostKind",
    "ImportedTags",
    "Library",
    "LibraryId",
    "LibraryLogo",
    "LibrarySettings",
    "Manifest",
    "ManifestEntry",
    "ManifestId",
    "ManifestImage",
    "ManifestInstruction",
    "ManifestRename",
    "ManualTag",
    "ManualTags",
    "ParsedId",
    "RefKind",
    "RenameDirection",
    "StoredArticle",
    "StoredImage",
    "TagMatch",
    "TagOrigin",
    "TagRule",
    "TagSelection",
    "TagSources",
    "Version",
    "VersionOrigin",
    "VersionRef",
    "close_paths",
]
