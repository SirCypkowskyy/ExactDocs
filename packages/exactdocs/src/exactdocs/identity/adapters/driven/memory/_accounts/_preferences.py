"""Each account's interface preferences."""

from collections.abc import Collection
from dataclasses import dataclass, field

from exactdocs.identity.models import AccountId, Preferences


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryPreferencesRepository:
    """Implements ``ports.driven.PreferencesRepository``. For tests."""

    preferences: dict[AccountId, Preferences] = field(default_factory=dict)
    """The saved preferences, by account."""

    async def get(self, account_id: AccountId) -> Preferences | None:
        """Return the preferences an account saved, or ``None`` when it never saved any.

        Args:
            account_id: The account.

        Returns:
            Its preferences, or ``None``.
        """
        return self.preferences.get(account_id)

    async def put(self, account_id: AccountId, preferences: Preferences) -> None:
        """Save an account's preferences, replacing the ones it had.

        Args:
            account_id: The account.
            preferences: Its new preferences.
        """
        self.preferences[account_id] = preferences

    async def opted_in(self, account_ids: Collection[AccountId]) -> frozenset[AccountId]:
        """Return the accounts among these that agreed to be on the people leaderboard.

        Args:
            account_ids: The accounts to ask about.

        Returns:
            Those that opted in.
        """
        return frozenset(
            account_id
            for account_id in account_ids
            if (saved := self.preferences.get(account_id)) is not None and saved.leaderboard_opt_in
        )
