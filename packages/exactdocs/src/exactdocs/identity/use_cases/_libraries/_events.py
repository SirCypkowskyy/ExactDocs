"""Entries of the access log."""

from uuid import uuid7

from exactdocs.identity.models import (
    AccessChange,
    AccessEvent,
    AccountId,
    LibraryGrant,
    LibraryRole,
)
from exactdocs_kernel import Clock


def _access_event(
    clock: Clock,
    library: str,
    actor: str | None,
    change: AccessChange,
    grant: LibraryGrant | None = None,
    previous_role: LibraryRole | None = None,
) -> AccessEvent:
    """Build an access log entry stamped now.

    Args:
        clock: The current time.
        library: The library ID, lower-case.
        actor: The account that made the change; ``None`` for the instance.
        change: What happened.
        grant: The grant given or taken away; ``None`` for a deletion.
        previous_role: The role the subject held before, if any.

    Returns:
        The event, with a new time-ordered ID.
    """
    return AccessEvent(
        id=str(uuid7()),
        library=library,
        at=clock.now(),
        actor=None if actor is None else AccountId(actor),
        change=change,
        kind=None if grant is None else grant.kind,
        subject=None if grant is None else grant.subject,
        role=None if grant is None else grant.role,
        previous_role=previous_role,
    )
