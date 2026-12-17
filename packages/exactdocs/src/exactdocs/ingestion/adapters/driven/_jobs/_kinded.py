"""What the job readers need of a job, or of a row of the jobs table."""

from typing import Protocol


class Kinded(Protocol):
    """A job, or a row of the jobs table."""

    @property
    def id(self) -> str:
        """The stored job ID."""
        ...

    @property
    def kind(self) -> str:
        """What the job does."""
        ...
