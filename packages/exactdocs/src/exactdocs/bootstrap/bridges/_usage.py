"""Usage learns who opted in to the people leaderboard, through identity."""

from collections.abc import Collection
from dataclasses import dataclass

from exactdocs.identity.dtos import LeaderboardPeopleQuery
from exactdocs.identity.ports.driving import FindLeaderboardPeople
from exactdocs.usage.models import Person


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentityLeaderboardPeople:
    """Implements usage's ``People`` port with identity's accounts and their opt-in (#510).

    Identity knows who opted in (``leaderboard_opt_in``) and who is enabled; whether the
    people leaderboard is on is the usage domain's own setting.
    """

    find_leaderboard_people: FindLeaderboardPeople
    """Identity's accounts that may be shown by name."""

    async def shown(self, account_ids: Collection[str]) -> list[Person]:
        """Return the accounts among these that may be shown by name, with their usernames.

        Args:
            account_ids: The accounts asked about.

        Returns:
            Those that exist, are enabled and opted in.
        """
        found = await self.find_leaderboard_people(
            LeaderboardPeopleQuery(account_ids=sorted(account_ids))
        )
        return [Person(id=person.id, username=person.username) for person in found.people]
