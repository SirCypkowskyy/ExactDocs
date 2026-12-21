"""Apply a sources file."""

import logging
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from functools import partial
from typing import Literal

from exactdocs.ingestion.constants import UNEXPECTED_ERROR
from exactdocs.ingestion.dtos import (
    AddLibraryCommand,
    AddVersionCommand,
    AppliedSources,
    ApplySourcesCommand,
    ChunkingIn,
    DisableAutoSyncCommand,
    LibraryOutcome,
    RemoveLibraryCommand,
    RemoveVersionCommand,
    SetAutoSyncCommand,
    SourcesPlanOut,
    TagRuleIn,
    UpdateLibrarySettingsCommand,
)
from exactdocs.ingestion.models import AutoSync, DeclaredLibrary, LibraryUpdate, SourcesField
from exactdocs.ingestion.ports.driven import LibraryTexts
from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    DisableAutoSync,
    RemoveLibrary,
    RemoveVersion,
    SetAutoSync,
    UpdateLibrarySettings,
)
from exactdocs.ingestion.use_cases._sources._applying import Applying
from exactdocs.ingestion.use_cases._sources._reader import SourcesReader
from exactdocs_kernel import DomainError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplySourcesUseCase:
    """Implements ``ports.driving.ApplySources`` with ingestion's own driving ports."""

    reader: SourcesReader
    """Computes the plan."""
    add_library: AddLibrary
    """Creates a library and queues its first import."""
    add_version: AddVersion
    """Queues the import of another ref."""
    update_library_settings: UpdateLibrarySettings
    """Stores paths, tag rules and chunking, and queues the re-processing."""
    set_auto_sync: SetAutoSync
    """Turns a scheduled check on, or changes it."""
    disable_auto_sync: DisableAutoSync
    """Turns a scheduled check off."""
    remove_version: RemoveVersion
    """Removes an undeclared version (``prune``)."""
    remove_library: RemoveLibrary
    """Removes an undeclared library (``prune``)."""
    texts: LibraryTexts
    """Stores a declared title and description the way an edit by hand is stored."""

    async def __call__(self, command: ApplySourcesCommand) -> AppliedSources:
        """Plan again, then create, update and (only with ``prune``) remove, library by library.

        Within a library the steps stop at the first failure; the other libraries go on.
        Settings are written only when the plan shows a change, so a second apply calls no
        write port.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan and the outcome per library.
        """
        plan = await self.reader.plan(command)
        results = [
            *[
                await self._step(d.library_id, "created", partial(self._create, d))
                for d in plan.create
            ],
            *[
                await self._step(u.library_id, "updated", partial(self._update, u))
                if u.writes
                else LibraryOutcome(library_id=u.library_id, action="unchanged", jobs=[])
                for u in plan.update
            ],
            *[LibraryOutcome(library_id=i, action="unchanged", jobs=[]) for i in plan.unchanged],
        ]
        if plan.prune:
            results += [
                await self._step(c.library_id, "removed", partial(self._remove, c.library_id))
                for c in plan.undeclared
            ]
        results += [
            LibraryOutcome(
                library_id=e.library_id,
                action="failed",
                jobs=[],
                error_code=e.code,
                error=e.message,
            )
            for e in plan.errors
        ]
        return AppliedSources(
            plan=SourcesPlanOut.from_model(plan),
            results=results,
            failed=sum(r.error is not None for r in results),
        )

    @staticmethod
    async def _step(
        library: str,
        action: Literal["created", "updated", "removed"],
        work: Callable[[Applying], Awaitable[None]],
    ) -> LibraryOutcome:
        """Run one library's writes; a failure is reported, not raised.

        Args:
            library: The library ID.
            action: What success means.
            work: The writes.

        Returns:
            What was done, with the error if a step failed.
        """
        applying = Applying()
        try:
            await work(applying)
        except Exception as exc:
            if isinstance(exc, DomainError):
                code, message = exc.code, str(exc)
            else:
                log.exception("applying the sources file to %s failed", library)
                code, message = UNEXPECTED_ERROR, "unexpected error; see the server log"
            return LibraryOutcome(
                library_id=library,
                action=action if applying.wrote else "failed",
                jobs=applying.jobs,
                error_code=code,
                error=message,
            )
        return LibraryOutcome(library_id=library, action=action, jobs=applying.jobs)

    async def _create(self, declared: DeclaredLibrary, applying: Applying) -> None:
        """Add the library with its first ref, then its other refs, then its schedule.

        Args:
            declared: The declaration.
            applying: Collects the jobs.
        """
        first, *others = declared.refs
        added = await self.add_library(
            AddLibraryCommand(
                url=declared.url.url,
                library_id=declared.library_id,
                ref=first,
                include_paths=list(declared.include or ()),
                exclude_paths=list(declared.exclude or ()),
                tag_rules=[
                    TagRuleIn(pattern=r.pattern, tag=r.tag) for r in declared.tag_rules or ()
                ],
                chunking=None if declared.chunking is None else ChunkingIn.of(declared.chunking),
                context7_paths=not declared.manages_paths,
            )
        )
        applying.wrote = True
        applying.jobs.append(added.job_id)
        if declared.title is not None or declared.description is not None:
            await self.texts.save(
                added.library_id, title=declared.title, description=declared.description
            )
        await self._add_refs(added.library_id, others, applying)
        if declared.auto_sync is not None:
            await self._schedule(added.library_id, declared.auto_sync)

    async def _update(self, update: LibraryUpdate, applying: Applying) -> None:
        """Store the changed settings, add the missing refs, set the schedule, prune versions.

        Settings the file does not manage are sent as stored: ``UpdateLibrarySettings`` takes
        paths and tag rules as a whole set.

        Args:
            update: The difference.
            applying: Collects the jobs.
        """
        library, declared = update.library_id, update.declared
        if update.text_changed:
            await self.texts.save(
                library,
                title=declared.title if SourcesField.TITLE in update.changed else None,
                description=declared.description
                if SourcesField.DESCRIPTION in update.changed
                else None,
            )
            applying.wrote = True
        if update.settings_changed:
            selection = update.selection
            stored = await self.update_library_settings(
                UpdateLibrarySettingsCommand(
                    library=library,
                    include_paths=list(selection.include),
                    exclude_paths=list(selection.exclude),
                    tag_rules=[TagRuleIn(pattern=r.pattern, tag=r.tag) for r in update.tag_rules],
                    chunking=None
                    if declared.chunking is None
                    else ChunkingIn.of(declared.chunking),
                )
            )
            applying.wrote = True
            if stored.job_id is not None:
                applying.jobs.append(stored.job_id)
        await self._add_refs(library, update.refs_to_add, applying)
        if update.auto_sync_changes:
            if declared.auto_sync is None:
                await self.disable_auto_sync(DisableAutoSyncCommand(library=library))
            else:
                await self._schedule(library, declared.auto_sync)
            applying.wrote = True
        if update.prune:
            for ref in update.undeclared_versions:
                removed = await self.remove_version(RemoveVersionCommand(library=library, ref=ref))
                applying.wrote = True
                if removed.collection_job_id is not None:
                    applying.jobs.append(removed.collection_job_id)

    async def _add_refs(self, library: str, refs: Sequence[str], applying: Applying) -> None:
        """Queue the import of each ref.

        Args:
            library: The library ID.
            refs: The refs to add.
            applying: Collects the jobs.
        """
        for ref in refs:
            added = await self.add_version(AddVersionCommand(library=library, ref=ref))
            applying.wrote = True
            applying.jobs.append(added.job_id)

    async def _schedule(self, library: str, auto_sync: AutoSync) -> None:
        """Turn the library's scheduled check on with the declared settings.

        Args:
            library: The library ID.
            auto_sync: The declared schedule.
        """
        await self.set_auto_sync(
            SetAutoSyncCommand(
                library=library,
                tag_pattern=auto_sync.tag_pattern,
                keep_last=auto_sync.keep_last,
                interval_minutes=auto_sync.interval_minutes,
                sync_branches=auto_sync.sync_branches,
            )
        )

    async def _remove(self, library: str, applying: Applying) -> None:
        """Remove an undeclared library (``prune``).

        Args:
            library: The library ID.
            applying: Collects the collection job.
        """
        removed = await self.remove_library(RemoveLibraryCommand(library=library))
        applying.wrote = True
        if removed.collection_job_id is not None:
            applying.jobs.append(removed.collection_job_id)
