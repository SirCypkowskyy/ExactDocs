"""Functions that map domain values to sources-file DTOs, and the file's JSON schema."""

from collections.abc import Sequence
from typing import Literal

from exactdocs.ingestion.constants import (
    SOURCES_SCHEMA_DIALECT,
    SOURCES_SCHEMA_TITLE,
)
from exactdocs.ingestion.dtos._settings import AutoSyncIn, ChunkingIn, TagRuleIn
from exactdocs.ingestion.dtos._sources._file import SourceLibrary, SourcesFile
from exactdocs.ingestion.models import (
    AutoSync,
    DeclaredLibrary,
    TagRule,
)


def sources_json_schema() -> dict[str, object]:
    """Return the JSON Schema of ``SourcesFile``: what is committed and served.

    Returns:
        The schema, with its dialect and title.
    """
    return {
        "$schema": SOURCES_SCHEMA_DIALECT,
        **SourcesFile.model_json_schema(),
        "title": SOURCES_SCHEMA_TITLE,
    }


def rules_out(rules: Sequence[TagRule]) -> list[TagRuleIn]:
    """Map tag rules to the boundary.

    Args:
        rules: The rules.

    Returns:
        The rules at the boundary.
    """
    return [TagRuleIn(pattern=r.pattern, tag=r.tag) for r in rules]


def schedule_out(auto_sync: AutoSync | None) -> AutoSyncIn | None:
    """Map a schedule's settings to the boundary.

    Args:
        auto_sync: The schedule; None: off.

    Returns:
        Its settings, or None.
    """
    if auto_sync is None:
        return None
    return AutoSyncIn(
        tag_pattern=auto_sync.tag_pattern,
        keep_last=auto_sync.keep_last,
        interval_minutes=auto_sync.interval_minutes,
        sync_branches=auto_sync.sync_branches,
    )


def declared_out(declared: DeclaredLibrary) -> SourceLibrary:
    """Map a declared library (normalized) back to a file entry, with its ID.

    Args:
        declared: The declaration.

    Returns:
        The entry, as plan lists it under `create`.
    """
    schedule: AutoSyncIn | Literal[False] | None = None
    if declared.manages_auto_sync:
        schedule = schedule_out(declared.auto_sync) or False
    return SourceLibrary(
        url=declared.url.url,
        id=declared.library_id,
        refs=list(declared.refs),
        include_paths=None if declared.include is None else list(declared.include),
        exclude_paths=None if declared.exclude is None else list(declared.exclude),
        tag_rules=None if declared.tag_rules is None else rules_out(declared.tag_rules),
        chunking=None if declared.chunking is None else ChunkingIn.of(declared.chunking),
        auto_sync=schedule,
        title=declared.title,
        description=declared.description,
    )
