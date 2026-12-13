from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.errors import SecretKeyRequiredError
from exactdocs.retrieval.models import ProviderProfile


@dataclass(frozen=True, slots=True, kw_only=True)
class NoStoredProfiles:
    """Implements ``ports.driven.ProviderProfiles`` for a process that stores none (read-only)."""

    async def all(self) -> Sequence[ProviderProfile]:
        """List nothing.

        Returns:
            No profile.
        """
        return ()

    async def get(self, name: str) -> ProviderProfile | None:
        """Find nothing.

        Args:
            name: The name asked for.

        Returns:
            ``None``.
        """
        del name
        return None

    async def save(self, profile: ProviderProfile) -> None:
        """Refuse to store.

        Args:
            profile: The profile.

        Raises:
            SecretKeyRequiredError: Always; this process cannot store profiles.
        """
        del profile
        raise SecretKeyRequiredError

    async def delete(self, name: str) -> bool:
        """Delete nothing.

        Args:
            name: The name asked for.

        Returns:
            False.
        """
        del name
        return False
