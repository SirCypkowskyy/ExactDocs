"""Tags: manual ones users set, imported ones, and the counts of a version."""

from exactdocs.catalog.use_cases._tags._by_version import GetVersionTagsUseCase
from exactdocs.catalog.use_cases._tags._facets import ListTagsUseCase
from exactdocs.catalog.use_cases._tags._imported import SetImportedTagsUseCase
from exactdocs.catalog.use_cases._tags._manual import SetManualTagsUseCase
from exactdocs.catalog.use_cases._tags._reapply import ApplyManualTagsUseCase
from exactdocs.catalog.use_cases._tags._tagger import ManualTagger

__all__ = [
    "ApplyManualTagsUseCase",
    "GetVersionTagsUseCase",
    "ListTagsUseCase",
    "ManualTagger",
    "SetImportedTagsUseCase",
    "SetManualTagsUseCase",
]
