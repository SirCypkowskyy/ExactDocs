"""What the job worker asks of the processes that share its database: slots and live jobs."""

from collections.abc import Awaitable, Callable, Collection
from contextlib import AbstractAsyncContextManager
from typing import Protocol

from exactdocs.ingestion.kinds import SlotState

type LiveJobs = Callable[[], Awaitable[Collection[str]]]
"""Tells the IDs of the jobs the runner has at that moment, in any process."""


class ExecutorSlots(Protocol):
    """Gives each process sharing DBOS's database an executor ID no live process has."""

    @property
    def claim_grace(self) -> float:
        """How long ``claim`` waits before it returns a slot whose executor left pending work."""
        ...

    def claim(self) -> AbstractAsyncContextManager[str]:
        """Return this process's executor ID, held until the context ends.

        Returns:
            A context manager that yields the ID; the lowest one free, so a restarted process
            usually gets the ID its predecessor had and DBOS resumes that one's workflows.
        """
        ...

    async def keep(self) -> SlotState:
        """Check that this process still holds its slot, taking it again if it was freed.

        Returns:
            Whether the slot is held, was taken again, or is lost.
        """
        ...

    def orphaned(
        self, executor_ids: Collection[str]
    ) -> AbstractAsyncContextManager[Collection[str]]:
        """Return those of the IDs no live process holds, held by this one while the context runs.

        Args:
            executor_ids: Executors that have pending workflows.

        Returns:
            A context manager that yields the IDs of dead executors.
        """
        ...

    def recovering(self, version: str) -> AbstractAsyncContextManager[None]:
        """Keep other processes from recovering jobs while the context runs; wait for one that does.

        On entry the workflows another version queued and no process has taken become this
        version's, each in one step: a live process of that version takes a workflow before it
        or not at all.

        Args:
            version: This build's ``STEPS_VERSION``.

        Returns:
            A context manager that one process at a time is in.
        """
        ...
