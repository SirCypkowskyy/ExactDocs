"""What planning and applying a sources file reports: creations, updates, errors, outcomes."""

from collections.abc import Sequence
from typing import Literal, Self

from pydantic import Field

from exactdocs.ingestion.constants import (
    CHANGE_JOBS,
)
from exactdocs.ingestion.dtos._additions import ChunkingIn, TagRuleIn
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._settings import (
    AutoSyncChange,
    AutoSyncIn,
    ChunkingChange,
    PathsChange,
    TagRulesChange,
    TextChange,
)
from exactdocs.ingestion.dtos._sources import SourceLibrary
from exactdocs.ingestion.models import (
    AutoSync,
    DeclaredLibrary,
    LibraryUpdate,
    SourcesField,
    SourcesPlan,
    TagRule,
)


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
                before=_rules_out(source.tag_rules), after=_rules_out(declared.tag_rules)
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
                before=_schedule_out(update.current.auto_sync),
                after=_schedule_out(declared.auto_sync),
            )
            if update.auto_sync_changes
            else None,
            job_kind=None if update.reprocess is None else CHANGE_JOBS[update.reprocess],
            undeclared_versions=list(update.undeclared_versions),
            remove_undeclared_versions=update.prune and bool(update.undeclared_versions),
        )


def _rules_out(rules: Sequence[TagRule]) -> list[TagRuleIn]:
    """Map tag rules to the boundary.

    Args:
        rules: The rules.

    Returns:
        The rules at the boundary.
    """
    return [TagRuleIn(pattern=r.pattern, tag=r.tag) for r in rules]


def _schedule_out(auto_sync: AutoSync | None) -> AutoSyncIn | None:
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
        schedule = _schedule_out(declared.auto_sync) or False
    return SourceLibrary(
        url=declared.url.url,
        id=declared.library_id,
        refs=list(declared.refs),
        include_paths=None if declared.include is None else list(declared.include),
        exclude_paths=None if declared.exclude is None else list(declared.exclude),
        tag_rules=None if declared.tag_rules is None else _rules_out(declared.tag_rules),
        chunking=None if declared.chunking is None else ChunkingIn.of(declared.chunking),
        auto_sync=schedule,
        title=declared.title,
        description=declared.description,
    )


class UndeclaredLibraryOut(Dto):
    """A library of the instance that the file does not declare."""

    library_id: str
    """The library ID, `/owner/repo`."""
    source_url: str
    """Its repository."""
    will_be_removed: bool
    """True with `prune`: apply removes it."""


class SourceErrorOut(Dto):
    """A declared library that cannot be reconciled; apply leaves it alone."""

    library_id: str
    """The declared library ID."""
    error: str
    """A stable machine code: `source_mismatch` (the ID exists with another repository URL)."""
    detail: str
    """What is wrong, for people."""


class SourcesPlanOut(Dto):
    """The difference between a sources file and the instance."""

    create: list[SourceLibrary]
    """Declared libraries that do not exist, normalized and with their ID."""
    update: list[LibraryUpdateOut]
    """Existing libraries that differ from their declaration, or have undeclared versions."""
    unchanged: list[str]
    """Existing libraries that match their declaration."""
    undeclared: list[UndeclaredLibraryOut]
    """Libraries the file does not declare."""
    errors: list[SourceErrorOut]
    """Declared libraries that cannot be reconciled."""
    prune: bool
    """Whether apply removes undeclared libraries and `manual` versions."""
    changes: bool
    """Whether apply would change anything (false: it calls no write)."""

    @classmethod
    def from_model(cls, plan: SourcesPlan) -> Self:
        """Map the plan.

        Args:
            plan: The plan.

        Returns:
            The plan at the boundary.
        """
        return cls(
            create=[declared_out(d) for d in plan.create],
            update=[LibraryUpdateOut.from_model(u) for u in plan.update],
            unchanged=list(plan.unchanged),
            undeclared=[
                UndeclaredLibraryOut(
                    library_id=c.library_id, source_url=c.source.url.url, will_be_removed=plan.prune
                )
                for c in plan.undeclared
            ],
            errors=[
                SourceErrorOut(library_id=e.library_id, error=e.code, detail=e.message)
                for e in plan.errors
            ],
            prune=plan.prune,
            changes=bool(
                plan.create
                or any(u.writes for u in plan.update)
                or (plan.prune and plan.undeclared)
            ),
        )


class LibraryOutcome(Dto):
    """What apply did with one library."""

    library_id: str
    """The library ID, `/owner/repo`."""
    action: Literal["created", "updated", "unchanged", "removed", "failed"]
    """What was done; `failed`: nothing was (an error of the plan, or the first write failed)."""
    jobs: list[str]
    """The jobs queued (`/jobs/{id}`): imports, re-processing, the collection of removed content."""
    error_code: str | None = Field(default=None)
    """The stable code of what failed, e.g. `unknown_ref`; null when nothing did."""
    error: str | None = Field(default=None)
    """What failed, for people; a library created or updated before it stays so."""


class AppliedSources(Dto):
    """The plan that was applied and what was done, library by library."""

    plan: SourcesPlanOut
    """The plan, computed again at apply time."""
    results: list[LibraryOutcome]
    """Created, then updated or unchanged, then removed libraries, then the plan's errors."""
    failed: int
    """How many libraries have an `error`."""
