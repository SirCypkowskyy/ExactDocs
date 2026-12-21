"""What one round of checks found and did."""

from dataclasses import dataclass, field

from exactdocs.ingestion.dtos import ScheduledChecks


@dataclass(frozen=True, slots=True, kw_only=True)
class Tally:
    """What a tick did so far."""

    checked: list[str] = field(default_factory=list)
    """The libraries checked."""
    imports: list[str] = field(default_factory=list)
    """IDs of the ``auto`` imports queued."""
    removed: list[str] = field(default_factory=list)
    """The ``auto`` versions removed, ``/owner/repo/ref``."""

    def out(self) -> ScheduledChecks:
        """Map the tally to the boundary.

        Returns:
            What the tick did.
        """
        return ScheduledChecks(checked=self.checked, imports=self.imports, removed=self.removed)
