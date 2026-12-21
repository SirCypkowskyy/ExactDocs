"""A library's contents: tagging articles, removing versions and libraries, collecting the rest."""

from exactdocs.ingestion.use_cases._contents._garbage import CollectGarbageUseCase
from exactdocs.ingestion.use_cases._contents._remove_library import RemoveLibraryUseCase
from exactdocs.ingestion.use_cases._contents._remove_version import RemoveVersionUseCase
from exactdocs.ingestion.use_cases._contents._tag import TagArticleUseCase

__all__ = [
    "CollectGarbageUseCase",
    "RemoveLibraryUseCase",
    "RemoveVersionUseCase",
    "TagArticleUseCase",
]
