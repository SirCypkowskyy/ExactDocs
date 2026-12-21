"""What ``SqliteExternalIdentityRepository`` reads without a transaction of its own."""

from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._external._identity_rows import as_identity
from exactdocs.identity.adapters.driven.sqlite._snapshots import origin_memberships
from exactdocs.identity.adapters.driven.sqlite._tables import (
    account_groups,
    account_roles,
    external_identities,
    origin,
)
from exactdocs.identity.models import AccountId, ExternalIdentity, Memberships


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalIdentityReads:
    """The links, groups and memberships the repository reads, each in one query or a few."""

    engine: AsyncEngine
    """The database engine."""

    async def get(self, issuer: str, subject: str) -> ExternalIdentity | None:
        """Return the link of this identity, or ``None``.

        Args:
            issuer: The provider's issuer.
            subject: The person's identifier at the issuer.

        Returns:
            The link, or ``None``.
        """
        query = select(external_identities).where(
            external_identities.c.issuer == issuer, external_identities.c.subject == subject
        )
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        return None if row is None else as_identity(row)

    async def get_for_account(self, account_id: AccountId) -> ExternalIdentity | None:
        """Return the account's origin, or ``None``.

        Args:
            account_id: The account's id.

        Returns:
            The identity the account was created through, or ``None``.
        """
        query = select(external_identities).where(
            external_identities.c.account_id == account_id, origin
        )
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        return None if row is None else as_identity(row)

    async def list_for_account(self, account_id: AccountId) -> list[ExternalIdentity]:
        """Return every identity linked to the account: its origin first, then by provider.

        Args:
            account_id: The account's id.

        Returns:
            The identities.
        """
        query = (
            select(external_identities)
            .where(external_identities.c.account_id == account_id)
            .order_by(external_identities.c.linked_at.is_not(None), external_identities.c.provider)
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return [as_identity(row) for row in rows]

    async def groups_by_account(self) -> Mapping[AccountId, tuple[str, list[str]]]:
        """Return the provider and the groups of every account created through a provider.

        Returns:
            For each account with an origin: the origin's provider name and its groups, sorted.
        """
        async with self.engine.connect() as connection:
            links = (
                await connection.execute(
                    select(external_identities.c.account_id, external_identities.c.provider).where(
                        origin
                    )
                )
            ).all()
            groups = (
                await connection.execute(
                    select(account_groups.c.account_id, account_groups.c.name).order_by(
                        account_groups.c.account_id, account_groups.c.name
                    )
                )
            ).all()
        found: dict[AccountId, tuple[str, list[str]]] = {
            AccountId(row.account_id): (row.provider, []) for row in links
        }
        for row in groups:
            if (entry := found.get(AccountId(row.account_id))) is not None:
                entry[1].append(row.name)
        return found

    async def groups_of(self, account_id: AccountId) -> frozenset[str]:
        """Return the groups of one account (empty for a local account).

        Args:
            account_id: The account.

        Returns:
            Its groups.
        """
        query = select(account_groups.c.name).where(account_groups.c.account_id == account_id)
        async with self.engine.connect() as connection:
            return frozenset((await connection.execute(query)).scalars())

    async def memberships_by_account(self) -> Mapping[AccountId, Memberships]:
        """Return the memberships of every account created through a provider.

        Returns:
            For each account with an origin: its provider, groups and role claim values.
        """
        async with self.engine.connect() as connection:
            return await origin_memberships(connection)

    async def memberships_of(self, account_id: AccountId) -> Memberships:
        """Return the account's origin provider, groups and role claim values.

        Args:
            account_id: The account.

        Returns:
            Its memberships; no provider for a local account.
        """
        provider = select(external_identities.c.provider).where(
            external_identities.c.account_id == account_id, origin
        )
        groups = select(account_groups.c.name).where(account_groups.c.account_id == account_id)
        roles = select(account_roles.c.name).where(account_roles.c.account_id == account_id)
        async with self.engine.connect() as connection:
            return Memberships(
                provider=(await connection.execute(provider)).scalar(),
                groups=frozenset((await connection.execute(groups)).scalars()),
                roles=frozenset((await connection.execute(roles)).scalars()),
            )
