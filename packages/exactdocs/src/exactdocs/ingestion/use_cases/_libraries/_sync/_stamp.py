"""Who a job a sync records or queues is queued by."""

from dataclasses import dataclass

from exactdocs.ingestion.models import Person, VersionOrigin


@dataclass(frozen=True, slots=True, kw_only=True)
class Stamp:
    """Who the jobs of one request are queued by."""

    origin: VersionOrigin
    """``auto`` when the instance asks on its own."""
    created_by: Person | None
    """The person whose request it is; ``None`` for the instance."""
