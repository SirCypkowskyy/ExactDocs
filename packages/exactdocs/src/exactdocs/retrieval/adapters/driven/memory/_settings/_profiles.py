"""The stored AI provider profiles, in a dict."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.models import ProviderProfile


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryProviderProfiles:
    """Implements ``ports.driven.ProviderProfiles`` in a dict keyed by name."""

    profiles: dict[str, ProviderProfile] = field(default_factory=dict)
    """Profile by name."""

    async def all(self) -> Sequence[ProviderProfile]:
        """List the profiles.

        Returns:
            Them, by name.
        """
        return [self.profiles[name] for name in sorted(self.profiles)]

    async def get(self, name: str) -> ProviderProfile | None:
        """Read one profile.

        Args:
            name: Its name.

        Returns:
            The profile, or ``None``.
        """
        return self.profiles.get(name)

    async def save(self, profile: ProviderProfile) -> None:
        """Create or replace a profile.

        Args:
            profile: The profile.
        """
        self.profiles[profile.name] = profile

    async def delete(self, name: str) -> bool:
        """Delete a profile.

        Args:
            name: Its name.

        Returns:
            Whether there was one.
        """
        return self.profiles.pop(name, None) is not None
