"""Which libraries are private."""

from collections.abc import Collection
from dataclasses import dataclass

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._tables import private_libraries
from exactdocs.identity.constants import ACCOUNTS_PER_QUERY


@dataclass(frozen=True, slots=True, kw_only=True)
class SqlitePrivateLibraries:
    """Implements ``ports.driven.PrivateLibraries`` (SQLite and PostgreSQL)."""

    engine: AsyncEngine
    """The database engine."""

    async def set_private(self, library: str, *, private: bool) -> None:
        """Note whether a library is private.

        Args:
            library: The library ID, lower-case.
            private: Whether it is.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(private_libraries).where(private_libraries.c.library == library)
            )
            if private:
                await connection.execute(insert(private_libraries).values(library=library))

    async def private_among(self, libraries: Collection[str]) -> frozenset[str]:
        """Return the private libraries among these.

        Args:
            libraries: Library IDs, lower-case.

        Returns:
            The private ones.
        """
        found: set[str] = set()
        names = sorted(set(libraries))
        async with self.engine.connect() as connection:
            for start in range(0, len(names), ACCOUNTS_PER_QUERY):
                query = select(private_libraries.c.library).where(
                    private_libraries.c.library.in_(names[start : start + ACCOUNTS_PER_QUERY])
                )
                found.update((await connection.execute(query)).scalars())
        return frozenset(found)
