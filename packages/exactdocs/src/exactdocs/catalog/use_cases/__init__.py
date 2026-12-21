"""Catalog use cases. Each one satisfies a driving port structurally, without inheriting it."""

from exactdocs.catalog.use_cases._articles import (
    FindStoredArticlesUseCase,
    GetArticleTitlesUseCase,
    GetArticleUseCase,
    GetAssetUseCase,
    GetInstructionFilesUseCase,
    ListArticlesUseCase,
)
from exactdocs.catalog.use_cases._libraries import (
    CreateLibraryUseCase,
    DiscardLibraryUseCase,
    GetLibraryUseCase,
    IsLibraryIdTakenUseCase,
    ListLibrariesUseCase,
    RemoveLibraryUseCase,
    SetLibrarySettingsUseCase,
    UpdateLibraryUseCase,
)
from exactdocs.catalog.use_cases._manifests import (
    ActivateManifestUseCase,
    CollectGarbageUseCase,
    CopyManifestUseCase,
    DiscardPendingManifestsUseCase,
    GetActiveManifestUseCase,
    GetManifestStatesUseCase,
    ListDefaultManifestsUseCase,
    StoreManifestUseCase,
)
from exactdocs.catalog.use_cases._profile import (
    ApplyLogoUseCase,
    ApplyReadmeUseCase,
    GetLogoUseCase,
)
from exactdocs.catalog.use_cases._renames import (
    ListRenamesUseCase,
    ReplaceRenamesUseCase,
    ResolveRenamedPathUseCase,
)
from exactdocs.catalog.use_cases._tags import (
    ApplyManualTagsUseCase,
    GetVersionTagsUseCase,
    ListTagsUseCase,
    ManualTagger,
    SetImportedTagsUseCase,
    SetManualTagsUseCase,
)
from exactdocs.catalog.use_cases._versions import (
    ListVersionsUseCase,
    PinDefaultVersionUseCase,
    RemoveVersionUseCase,
    ResolveVersionUseCase,
)

__all__ = [
    "ActivateManifestUseCase",
    "ApplyLogoUseCase",
    "ApplyManualTagsUseCase",
    "ApplyReadmeUseCase",
    "CollectGarbageUseCase",
    "CopyManifestUseCase",
    "CreateLibraryUseCase",
    "DiscardLibraryUseCase",
    "DiscardPendingManifestsUseCase",
    "FindStoredArticlesUseCase",
    "GetActiveManifestUseCase",
    "GetArticleTitlesUseCase",
    "GetArticleUseCase",
    "GetAssetUseCase",
    "GetInstructionFilesUseCase",
    "GetLibraryUseCase",
    "GetLogoUseCase",
    "GetManifestStatesUseCase",
    "GetVersionTagsUseCase",
    "IsLibraryIdTakenUseCase",
    "ListArticlesUseCase",
    "ListDefaultManifestsUseCase",
    "ListLibrariesUseCase",
    "ListRenamesUseCase",
    "ListTagsUseCase",
    "ListVersionsUseCase",
    "ManualTagger",
    "PinDefaultVersionUseCase",
    "RemoveLibraryUseCase",
    "RemoveVersionUseCase",
    "ReplaceRenamesUseCase",
    "ResolveRenamedPathUseCase",
    "ResolveVersionUseCase",
    "SetImportedTagsUseCase",
    "SetLibrarySettingsUseCase",
    "SetManualTagsUseCase",
    "StoreManifestUseCase",
    "UpdateLibraryUseCase",
]
