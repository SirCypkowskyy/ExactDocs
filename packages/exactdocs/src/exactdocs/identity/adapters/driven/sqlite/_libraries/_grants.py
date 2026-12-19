"""Who holds which role on a library."""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Delete, delete, insert, or_, select, update
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._tables import library_grants
from exactdocs.identity.models import AccountId, LibraryGrant, LibraryRole, SubjectKind


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteLibraryGrantRepository:
    """Implements ``ports.driven.LibraryGrantRepository`` (SQLite and PostgreSQL)."""

    engine: AsyncEngine
    """The database engine."""

    async def matching(
        self, libraries: Collection[str], *, account_id: AccountId, groups: frozenset[str]
    ) -> list[LibraryGrant]:
        """Return the grants on these libraries that apply to an account or one of its groups.

        Args:
            libraries: Library IDs, lower-case.
            account_id: The account.
            groups: The account's groups.

        Returns:
            The grants to the account itself and to each of its groups.
        """
        if not libraries:
            return []
        who = (library_grants.c.kind == SubjectKind.USER.value) & (
            library_grants.c.subject == account_id
        )
        if groups:
            who = or_(
                who,
                (library_grants.c.kind == SubjectKind.GROUP.value)
                & library_grants.c.subject.in_(sorted(groups)),
            )
        query = select(library_grants).where(library_grants.c.library.in_(sorted(libraries)), who)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return [_grant(row) for row in rows]

    async def for_library(self, library: str) -> list[LibraryGrant]:
        """Return every grant on a library.

        Args:
            library: The library ID, lower-case.

        Returns:
            The grants, users first, each kind by subject.
        """
        query = (
            select(library_grants)
            .where(library_grants.c.library == library)
            .order_by(library_grants.c.kind.desc(), library_grants.c.subject)
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return [_grant(row) for row in rows]

    async def get(self, library: str, kind: SubjectKind, subject: str) -> LibraryGrant | None:
        """Return the grant of one user or group on a library, or ``None``.

        Args:
            library: The library ID, lower-case.
            kind: Whether ``subject`` is an account ID or a group name.
            subject: The account ID or the group name.

        Returns:
            The grant, or ``None``.
        """
        query = select(library_grants).where(
            library_grants.c.library == library,
            library_grants.c.kind == kind.value,
            library_grants.c.subject == subject,
        )
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        return None if row is None else _grant(row)

    async def put(self, grant: LibraryGrant) -> None:
        """Store a grant, replacing the role the subject had on the library.

        Args:
            grant: The grant.
        """
        async with self.engine.begin() as connection:
            await connection.execute(_delete_grant(grant.library, grant.kind, grant.subject))
            await connection.execute(insert(library_grants).values(_grant_values(grant)))

    async def remove(self, library: str, kind: SubjectKind, subject: str) -> bool:
        """Delete one grant.

        Args:
            library: The library ID, lower-case.
            kind: Whether ``subject`` is an account ID or a group name.
            subject: The account ID or the group name.

        Returns:
            ``False`` when there was no such grant.
        """
        async with self.engine.begin() as connection:
            result = await connection.execute(_delete_grant(library, kind, subject))
        return result.rowcount > 0

    async def claim(self, library: str, account_id: AccountId) -> None:
        """Replace every grant on a library by the creator's, in one transaction.

        Args:
            library: The library ID, lower-case.
            account_id: The creator.
        """
        creator = LibraryGrant(
            library=library, kind=SubjectKind.USER, subject=account_id, role=LibraryRole.CREATOR
        )
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(library_grants).where(library_grants.c.library == library)
            )
            await connection.execute(insert(library_grants).values(_grant_values(creator)))

    async def transfer(self, library: str, account_id: AccountId) -> list[AccountId]:
        """Make the account the library's creator in one transaction; the creators become admins.

        Args:
            library: The library ID, lower-case.
            account_id: The new creator.

        Returns:
            The accounts that were the library's creator before.
        """
        creator = LibraryGrant(
            library=library, kind=SubjectKind.USER, subject=account_id, role=LibraryRole.CREATOR
        )
        demote = (
            update(library_grants)
            .where(
                library_grants.c.library == library,
                library_grants.c.kind == SubjectKind.USER.value,
                library_grants.c.role == LibraryRole.CREATOR.value,
            )
            .values(role=LibraryRole.ADMIN.value)
            .returning(library_grants.c.subject)
        )
        async with self.engine.begin() as connection:
            previous = [AccountId(row.subject) for row in await connection.execute(demote)]
            await connection.execute(_delete_grant(library, SubjectKind.USER, account_id))
            await connection.execute(insert(library_grants).values(_grant_values(creator)))
        return sorted(previous)

    async def clear(self, library: str) -> None:
        """Delete every grant on a library.

        Args:
            library: The library ID, lower-case.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(library_grants).where(library_grants.c.library == library)
            )


def _delete_grant(library: str, kind: SubjectKind, subject: str) -> Delete:
    """Return the ``DELETE`` of one grant's row.

    Args:
        library: The library ID.
        kind: Whether ``subject`` is an account ID or a group name.
        subject: The account ID or the group name.

    Returns:
        The statement for that row.
    """
    return delete(library_grants).where(
        library_grants.c.library == library,
        library_grants.c.kind == kind.value,
        library_grants.c.subject == subject,
    )


def _grant_values(grant: LibraryGrant) -> dict[str, str]:
    """Return the ``library_grants`` row of a grant.

    Args:
        grant: The grant.

    Returns:
        Its column values.
    """
    return {
        "library": grant.library,
        "kind": grant.kind.value,
        "subject": grant.subject,
        "role": grant.role.value,
    }


def _grant(row: Row[Any]) -> LibraryGrant:
    """Map a ``library_grants`` row to its entity.

    Args:
        row: The row.

    Returns:
        The grant.
    """
    return LibraryGrant(
        library=row.library,
        kind=SubjectKind(row.kind),
        subject=row.subject,
        role=LibraryRole(row.role),
    )
