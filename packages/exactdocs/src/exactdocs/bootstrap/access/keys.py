"""Open the provider box and derive separate keys for the two retrieval caches."""

from dataclasses import dataclass, field
from typing import Self

from exactdocs.bootstrap.access.instance_secrets import (
    agent_cache_key,
    existing_secret_box,
    hyde_cache_key,
    secret_box,
)
from exactdocs.bootstrap.constants import AI_KEYS_PURPOSE
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.ports.driven import SecretBox


@dataclass(frozen=True, slots=True, kw_only=True)
class AiKeys:
    """Each use has its own HKDF purpose, even when the instance secret is shared."""

    provider_box: SecretBox | None = field(repr=False)
    """Opens stored provider credentials."""
    hyde_cache_key: bytes | None = field(repr=False)
    """Authenticates cached HyDE queries."""
    agent_cache_key: bytes | None = field(repr=False)
    """Authenticates cached agent questions when the cache is enabled."""

    @classmethod
    def open(cls, settings: Settings, *, read_only: bool) -> Self:
        """Open the provider box first so both caches can reuse the instance key file.

        Args:
            settings: Instance secrets and cache configuration.
            read_only: Never create a key file in this mode.

        Returns:
            The keys available to this process.
        """
        box = existing_secret_box if read_only else secret_box
        return cls(
            provider_box=box(settings, AI_KEYS_PURPOSE),
            hyde_cache_key=hyde_cache_key(settings, create=not read_only),
            agent_cache_key=agent_cache_key(settings, create=not read_only),
        )
