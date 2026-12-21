"""Provider profiles, the keys they hold, and the roles and thinking levels they serve."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import LibraryAi, ProviderProfile, ThinkingLevel


class ModelRoles(Protocol):
    """Resolve available roles on every search so edits take effect immediately.

    ``AiProviders`` checks instance roles, profiles and library overrides. Libraries with
    AI disabled have no roles and send nothing to a provider.
    """

    async def configured(
        self, library: str | None, ai: LibraryAi | None = None
    ) -> frozenset[ModelRole]:
        """Say which roles a search of ``library`` may use.

        Args:
            library: Library ID or ``None`` for the instance.
            ai: Proposed overrides, or ``None`` to read the current ones.

        Returns:
            The roles; empty when nothing is configured or the library has AI off (BM25 only).
        """
        ...


class RoleThinkingLevels(Protocol):
    """The thinking levels of the instance's ``llm`` and ``judge`` roles set over the REST API.

    A level set in the environment or the configuration file wins over a stored one (#421).
    """

    async def levels(self) -> Mapping[ModelRole, ThinkingLevel]:
        """Read every stored level.

        Returns:
            Each role's level; a role without one is missing.
        """
        ...

    async def save(self, role: ModelRole, level: ThinkingLevel | None) -> None:
        """Store a role's level, or clear it.

        Args:
            role: ``llm`` or ``judge``.
            level: The level; ``None`` removes it.
        """
        ...


class ProviderProfiles(Protocol):
    """The provider profiles stored over the REST API (the environment's are given read-only).

    Names are lower case. A sealed key is stored as sealed; this port never sees a plaintext key.
    """

    async def all(self) -> Sequence[ProviderProfile]:
        """List every stored profile.

        Returns:
            The profiles, by name.
        """
        ...

    async def get(self, name: str) -> ProviderProfile | None:
        """Read one profile.

        Args:
            name: Its name.

        Returns:
            The profile, or ``None``.
        """
        ...

    async def save(self, profile: ProviderProfile) -> None:
        """Create or replace a profile.

        Args:
            profile: The profile (``origin`` ``api``).
        """
        ...

    async def delete(self, name: str) -> bool:
        """Delete a profile.

        Args:
            name: Its name.

        Returns:
            Whether there was one.
        """
        ...


class SecretBox(Protocol):
    """Seals provider keys before they are stored (bootstrap's Fernet box, its own HKDF purpose).

    Nothing here logs or raises with a key or a sealed text.
    """

    def seal(self, plaintext: str) -> str:
        """Encrypt and authenticate a key.

        Args:
            plaintext: The key.

        Returns:
            The sealed text, safe to store.
        """
        ...

    def open(self, sealed: str) -> str:
        """Decrypt a sealed key.

        Args:
            sealed: What ``seal`` returned.

        Returns:
            The key.
        """
        ...
