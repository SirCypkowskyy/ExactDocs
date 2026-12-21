"""What re-processing one version did: the result of the durable step of each version."""

from dataclasses import dataclass, replace
from typing import Self

from exactdocs.ingestion.models import FileProblem


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionOutcome:
    """What re-processing one version did: the result of its durable step (plain data)."""

    chunked: int = 0
    """Articles cut into chunks."""
    reused: int = 0
    """Articles whose stored chunks were reused."""
    parsed: int = 0
    """Articles parsed."""
    taken: int = 0
    """Articles taken as stored."""
    problems: tuple[FileProblem, ...] = ()
    """The version's file problems, each reason starting with its ref."""
    failure: tuple[str, str] | None = None
    """``(code, reason)`` when the version could not be re-processed and kept what it had."""

    def plus(self, other: Self) -> Self:
        """Return the counters of both added up (problems and failure are left out).

        Args:
            other: Another version's outcome.

        Returns:
            The sums.
        """
        return replace(
            self,
            chunked=self.chunked + other.chunked,
            reused=self.reused + other.reused,
            parsed=self.parsed + other.parsed,
            taken=self.taken + other.taken,
            problems=(),
            failure=None,
        )
