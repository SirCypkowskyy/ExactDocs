"""What applying a sources file changes in one library, setting by setting."""

from typing import Self

from exactdocs.ingestion.constants import (
    CHANGE_JOBS,
)
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._settings import AutoSyncIn, ChunkingIn, TagRuleIn
from exactdocs.ingestion.dtos._sources._mappers import rules_out, schedule_out
from exactdocs.ingestion.models import (
    LibraryUpdate,
    SourcesField,
)


class PathsChange(Dto):
    """A managed path list as stored and as declared."""

    before: list[str]
    """As stored."""
    after: list[str]
    """As declared, normalized."""


class TagRulesChange(Dto):
    """The managed tag rules as stored and as declared."""

    before: list[TagRuleIn]
    """As stored."""
    after: list[TagRuleIn]
    """As declared, normalized."""


class ChunkingChange(Dto):
    """The managed chunking as stored and as declared."""

    before: ChunkingIn
    """As stored."""
    after: ChunkingIn
    """As declared."""


class TextChange(Dto):
    """A managed title or description as stored and as declared."""

    before: str
    """As stored."""
    after: str
    """As declared, cleaned the way an edit by hand is."""


class AutoSyncChange(Dto):
    """The managed scheduled check as it is and as declared; null is off."""

    before: AutoSyncIn | None
    """As it is; null: off."""
    after: AutoSyncIn | None
    """As declared; null: off."""


class LibraryUpdateOut(Dto):
    """What apply changes in an existing library; null or empty: nothing of that kind."""

    library_id: str
    """The library ID, `/owner/repo`."""
    include_paths: PathsChange | None
    """The include paths, when they change."""
    exclude_paths: PathsChange | None
    """The exclude paths, when they change."""
    tag_rules: TagRulesChange | None
    """The tag rules, when they change."""
    chunking: ChunkingChange | None
    """The chunking, when it changes."""
    title: TextChange | None
    """The title, when it changes."""
    description: TextChange | None
    """The description, when it changes."""
    refs_to_add: list[str]
    """Declared refs that are neither versions nor being imported: each queues an import."""
    auto_sync: AutoSyncChange | None
    """The scheduled check, when it is turned on, off or changed."""
    job_kind: str | None
    """The job the settings change queues: `reprocess`, `rechunk` or `retag`; null: none."""
    undeclared_versions: list[str]
    """`manual` versions the file does not declare (`auto` ones belong to the schedule)."""
    remove_undeclared_versions: bool
    """True with `prune`: apply removes `undeclared_versions`."""

    @classmethod
    def from_model(cls, update: LibraryUpdate) -> Self:
        """Map one library's difference.

        Args:
            update: The difference.

        Returns:
            It at the boundary.
        """
        declared, source = update.declared, update.current.source
        changed = set(update.changed)

        def paths(
            name: SourcesField, before: tuple[str, ...], after: tuple[str, ...] | None
        ) -> PathsChange | None:
            """Describe one path list when it changes.

            Args:
                name: Which list.
                before: As stored.
                after: As declared.

            Returns:
                The change, or None.
            """
            if name not in changed or after is None:
                return None
            return PathsChange(before=list(before), after=list(after))

        return cls(
            library_id=update.library_id,
            include_paths=paths(
                SourcesField.INCLUDE_PATHS, source.selection.include, declared.include
            ),
            exclude_paths=paths(
                SourcesField.EXCLUDE_PATHS, source.selection.exclude, declared.exclude
            ),
            tag_rules=TagRulesChange(
                before=rules_out(source.tag_rules), after=rules_out(declared.tag_rules)
            )
            if SourcesField.TAG_RULES in changed and declared.tag_rules is not None
            else None,
            chunking=ChunkingChange(
                before=ChunkingIn.of(source.chunking), after=ChunkingIn.of(declared.chunking)
            )
            if SourcesField.CHUNKING in changed and declared.chunking is not None
            else None,
            title=TextChange(before=source.title, after=declared.title or "")
            if SourcesField.TITLE in changed
            else None,
            description=TextChange(before=source.description, after=declared.description or "")
            if SourcesField.DESCRIPTION in changed
            else None,
            refs_to_add=list(update.refs_to_add),
            auto_sync=AutoSyncChange(
                before=schedule_out(update.current.auto_sync),
                after=schedule_out(declared.auto_sync),
            )
            if update.auto_sync_changes
            else None,
            job_kind=None if update.reprocess is None else CHANGE_JOBS[update.reprocess],
            undeclared_versions=list(update.undeclared_versions),
            remove_undeclared_versions=update.prune and bool(update.undeclared_versions),
        )
