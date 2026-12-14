"""The plan of a sources file and the outcome of applying it."""

from typing import Literal, Self

from pydantic import Field

from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._sources._changes import LibraryUpdateOut
from exactdocs.ingestion.dtos._sources._file import SourceLibrary
from exactdocs.ingestion.dtos._sources._mappers import declared_out
from exactdocs.ingestion.models import (
    SourcesPlan,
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
