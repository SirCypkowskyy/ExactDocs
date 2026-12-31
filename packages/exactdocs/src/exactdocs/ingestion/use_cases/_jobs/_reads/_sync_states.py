"""List the libraries whose latest jobs are in given states."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import LibrariesInSyncStates, SyncStatesQuery
from exactdocs.ingestion.kinds import JobState, SyncState
from exactdocs.ingestion.ports.driven import AccessPolicy, JobRepository
from exactdocs.ingestion.use_cases._github_app._libraries._lost import LostLibraries


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibrariesInSyncStatesUseCase:
    """Implements ``ports.driving.ListLibrariesInSyncStates``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides which libraries the caller may read."""
    lost: LostLibraries
    """Finds the libraries that nothing reads any more."""

    async def __call__(self, query: SyncStatesQuery) -> LibrariesInSyncStates:
        """Name the libraries whose newest ``import`` or ``refresh`` job is in one of the states.

        One that synced and cannot be read any more has ``no_access`` instead of ``succeeded``; a
        failure keeps its own state, which says more.

        One grouped query for every library's latest sync, then one question to the library
        roles for all of them.

        Args:
            query: The states.

        Returns:
            The readable libraries among them, case-folded and sorted.
        """
        wanted = set(query.states)
        states = await self.jobs.sync_states()
        lost = await self.lost.ids()
        matching = [
            library
            for library, state in states.items()
            if (
                SyncState.NO_ACCESS
                if state is JobState.SUCCEEDED and library.casefold() in lost
                else SyncState(state)
            )
            in wanted
        ]
        readable = await self.access.readable(matching)
        return LibrariesInSyncStates(
            libraries=sorted({lib.casefold() for lib in matching} & set(readable))
        )
