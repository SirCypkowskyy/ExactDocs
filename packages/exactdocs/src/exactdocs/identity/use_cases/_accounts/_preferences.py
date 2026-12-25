"""Interface preferences and who may be shown on the people leaderboard."""

from dataclasses import dataclass, replace

from exactdocs.identity.dtos import (
    AccountPreferences,
    GetPreferencesQuery,
    LeaderboardPeople,
    LeaderboardPeopleQuery,
    LeaderboardPerson,
    SavePreferencesCommand,
)
from exactdocs.identity.models import AccountId
from exactdocs.identity.ports.driven import AccountRepository, PreferencesRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class GetPreferencesUseCase:
    """Implements ``ports.driving.GetPreferences``."""

    preferences: PreferencesRepository
    """Where each account's interface preferences are saved."""

    async def __call__(self, query: GetPreferencesQuery) -> AccountPreferences:
        """Return the account's saved preferences, or the defaults when it saved none.

        Args:
            query: The account.

        Returns:
            Its preferences, and whether it saved them.
        """
        return AccountPreferences.from_model(
            await self.preferences.get(AccountId(query.account_id))
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class SavePreferencesUseCase:
    """Implements ``ports.driving.SavePreferences``."""

    preferences: PreferencesRepository
    """Where each account's interface preferences are saved."""

    async def __call__(self, command: SavePreferencesCommand) -> AccountPreferences:
        """Save the account's preferences, replacing the ones it had.

        Saving the defaults saves them too: the account then has preferences of its own, which
        win over a browser's on the next sign-in. A save that leaves a setting out (a client older
        than it) keeps the account's saved choice, so it neither opts the person in to the
        leaderboard nor drops a choice it never showed.

        Args:
            command: The account and its new preferences.

        Returns:
            The preferences as saved.
        """
        account_id = AccountId(command.account_id)
        chosen = command.preferences.to_model()
        left_out = type(command.preferences).model_fields.keys() - (
            command.preferences.model_fields_set
        )
        if left_out and (saved := await self.preferences.get(account_id)) is not None:
            chosen = replace(chosen, **{name: getattr(saved, name) for name in left_out})
        await self.preferences.put(account_id, chosen)
        return AccountPreferences.from_model(chosen)


@dataclass(frozen=True, slots=True, kw_only=True)
class FindLeaderboardPeopleUseCase:
    """Implements ``ports.driving.FindLeaderboardPeople``."""

    preferences: PreferencesRepository
    """Where each account's interface preferences are saved."""
    accounts: AccountRepository
    """The accounts, for their usernames and whether they are disabled."""

    async def __call__(self, query: LeaderboardPeopleQuery) -> LeaderboardPeople:
        """Return the accounts among those asked about that opted in, exist and are enabled.

        One query finds who opted in; only those accounts are then read, one by one.

        Args:
            query: The accounts asked about.

        Returns:
            Those that may be shown by name, sorted by ID.
        """
        opted = await self.preferences.opted_in({AccountId(i) for i in query.account_ids})
        people = []
        for account_id in sorted(opted):
            account = await self.accounts.get_by_id(account_id)
            if account is not None and not account.is_disabled:
                people.append(LeaderboardPerson(id=account.id, username=str(account.username)))
        return LeaderboardPeople(people=people)
