"""What the instruction-file step of an import found: the files kept and the ones turned away."""

from dataclasses import dataclass

from exactdocs.ingestion.models import ImportedInstruction
from exactdocs.ingestion.use_cases._imports._skips import Skip


@dataclass(frozen=True, slots=True, kw_only=True)
class Instructions:
    """What the instruction-file step found: the files kept, the ones turned away."""

    files: tuple[ImportedInstruction, ...] = ()
    """The files read, in the order looked for."""
    skipped: tuple[Skip, ...] = ()
    """The files that exist but cannot be kept, with why."""
    failure: str | None = None
    """Why none could be read at all (the error's class only), listed as a job problem."""
