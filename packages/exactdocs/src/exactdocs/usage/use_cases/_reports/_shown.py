"""Who may be shown by name."""

from collections.abc import Collection

from exactdocs.usage.models import (
    UsagePolicy,
)
from exactdocs.usage.ports.driven import People


async def shown_people(
    people: People, policy: UsagePolicy, accounts: Collection[str]
) -> dict[str, str]:
    """Return the people who may be shown by name among these accounts, with their usernames.

    Nobody while the people leaderboard is off.

    Args:
        people: Who opted in.
        policy: Whether the people leaderboard is on.
        accounts: The accounts asked about.

    Returns:
        Each shown account's username.
    """
    if not policy.people_leaderboard or not accounts:
        return {}
    return {person.id: person.username for person in await people.shown(accounts)}
