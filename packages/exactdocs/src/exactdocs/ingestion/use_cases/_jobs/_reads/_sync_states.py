"""List the libraries whose latest jobs are in given states."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import LibrariesInSyncStates, SyncStatesQuery
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibrariesInSyncStatesUseCase:
    """Implements ``ports.driving.ListLibrariesInSyncStates``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides which libraries the caller may read."""

    async def __call__(self, query: SyncStatesQuery) -> LibrariesInSyncStates:
        """Name the libraries whose newest ``import`` or ``refresh`` job is in one of the states.

        One grouped query for every library's latest sync, then one question to the library
        roles for all of them.

        Args:
            query: The states.

        Returns:
            The readable libraries among them, case-folded and sorted.
        """
        wanted = set(query.states)
        matching = [
            library for library, state in (await self.jobs.sync_states()).items() if state in wanted
        ]
        readable = await self.access.readable(matching)
        return LibrariesInSyncStates(
            libraries=sorted({lib.casefold() for lib in matching} & set(readable))
        )
