"""The store of the provider profiles."""

import json
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._profiles._rows import stored_profile
from exactdocs.retrieval.adapters.driven.sqlite._tables import ai_providers
from exactdocs.retrieval.constants._ai import STORED_PROFILE_FIELDS
from exactdocs.retrieval.models import ProviderProfile


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteProviderProfiles:
    """Implements ``ports.driven.ProviderProfiles`` in ``retrieval_ai_providers``.

    A stored profile that no longer validates (a later release tightened a rule) is skipped and
    logged by name; fix it over the REST API.
    """

    engine: AsyncEngine
    """The application database."""

    async def all(self) -> Sequence[ProviderProfile]:
        """List the stored profiles.

        Returns:
            Them, by name.
        """
        async with self.engine.connect() as connection:
            rows = (
                await connection.execute(select(ai_providers).order_by(ai_providers.c.name))
            ).all()
        return [p for row in rows if (p := stored_profile(row)) is not None]

    async def get(self, name: str) -> ProviderProfile | None:
        """Read one profile.

        Args:
            name: Its name.

        Returns:
            The profile, or ``None``.
        """
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(select(ai_providers).where(ai_providers.c.name == name))
            ).first()
        return None if row is None else stored_profile(row)

    async def save(self, profile: ProviderProfile) -> None:
        """Create or replace a profile.

        Args:
            profile: The profile.
        """
        values = {
            "kind": profile.kind.value,
            "settings": json.dumps(
                {
                    **{name: getattr(profile, name) for name in STORED_PROFILE_FIELDS},
                    "headers": [list(pair) for pair in profile.headers],
                },
                sort_keys=True,
            ),
            "sealed_key": profile.sealed_key,
        }
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(
                delete(ai_providers).where(ai_providers.c.name == profile.name)
            )
            await connection.execute(insert(ai_providers).values(name=profile.name, **values))

    async def delete(self, name: str) -> bool:
        """Delete a profile.

        Args:
            name: Its name.

        Returns:
            Whether there was one.
        """
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            result = await connection.execute(
                delete(ai_providers).where(ai_providers.c.name == name)
            )
        return result.rowcount > 0
