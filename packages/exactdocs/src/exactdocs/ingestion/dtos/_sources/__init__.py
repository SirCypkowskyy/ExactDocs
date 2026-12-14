"""The sources file: its entries, what applying it changes, the plan and the outcome."""

from exactdocs.ingestion.dtos._sources._changes import (
    AutoSyncChange,
    ChunkingChange,
    LibraryUpdateOut,
    PathsChange,
    TagRulesChange,
    TextChange,
)
from exactdocs.ingestion.dtos._sources._file import (
    ApplySourcesCommand,
    PlanSourcesCommand,
    SourceLibrary,
    SourcesFile,
)
from exactdocs.ingestion.dtos._sources._mappers import (
    declared_out,
    sources_json_schema,
)
from exactdocs.ingestion.dtos._sources._plans import (
    AppliedSources,
    LibraryOutcome,
    SourceErrorOut,
    SourcesPlanOut,
    UndeclaredLibraryOut,
)

__all__ = [
    "AppliedSources",
    "ApplySourcesCommand",
    "AutoSyncChange",
    "ChunkingChange",
    "LibraryOutcome",
    "LibraryUpdateOut",
    "PathsChange",
    "PlanSourcesCommand",
    "SourceErrorOut",
    "SourceLibrary",
    "SourcesFile",
    "SourcesPlanOut",
    "TagRulesChange",
    "TextChange",
    "UndeclaredLibraryOut",
    "declared_out",
    "sources_json_schema",
]
