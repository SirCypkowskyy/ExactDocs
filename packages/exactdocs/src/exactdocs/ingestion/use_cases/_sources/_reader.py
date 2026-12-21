"""Read a sources file against the libraries that exist."""

from dataclasses import dataclass
from itertools import starmap

from exactdocs.ingestion.dtos import PlanSourcesCommand
from exactdocs.ingestion.models import CurrentLibrary, SourcesPlan, plan_sources
from exactdocs.ingestion.ports.driven import (
    AutoSyncStore,
    JobRepository,
    KnownLibraries,
    LibrarySources,
)
from exactdocs.ingestion.use_cases._busy import busy_refs
from exactdocs.ingestion.use_cases._sources._entries import declared_entry
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcesReader:
    """Reads the instance a sources file is compared with, and computes the plan."""

    known: KnownLibraries
    """Lists the libraries."""
    sources: LibrarySources
    """Reads a library's repository, settings and versions."""
    jobs: JobRepository
    """Tells which imports are queued or running."""
    schedules: AutoSyncStore
    """Reads the libraries' scheduled checks."""

    async def plan(self, command: PlanSourcesCommand) -> SourcesPlan:
        """Normalize the file, read the instance and compare them.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan.
        """
        declared = list(starmap(declared_entry, enumerate(command.sources.libraries)))
        current = [
            found
            for known in await self.known.all()
            if (found := await self._current(known.library_id))
        ]
        return plan_sources(declared, current, prune=command.prune)

    async def _current(self, library: str) -> CurrentLibrary | None:
        """Read one library as a sources file can declare it.

        Args:
            library: The library ID.

        Returns:
            The library, or None when it was removed meanwhile.
        """
        try:
            source = await self.sources.get(library)
            versions = await self.sources.imported_versions(library)
        except NotFoundError:
            return None
        busy = busy_refs(await self.jobs.list_unfinished_for_library(library))
        return CurrentLibrary(
            library_id=library.lower(),
            source=source,
            versions=tuple(versions),
            busy_refs=frozenset(busy),
            auto_sync=await self.schedules.get(library),
        )
