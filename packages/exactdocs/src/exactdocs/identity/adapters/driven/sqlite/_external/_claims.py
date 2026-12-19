"""An account's provider claims, written in the caller's transaction."""

from sqlalchemy import delete, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.identity.adapters.driven.sqlite._account_rows import account_values
from exactdocs.identity.adapters.driven.sqlite._external._identity_rows import identity_values
from exactdocs.identity.adapters.driven.sqlite._tables import (
    account_groups,
    account_roles,
    accounts,
    external_identities,
)
from exactdocs.identity.models import Account, ExternalIdentity


async def insert_origin(
    connection: AsyncConnection,
    account: Account,
    identity: ExternalIdentity,
    groups: frozenset[str],
    roles: frozenset[str],
) -> None:
    """Insert a linked account and its claims in the same transaction.

    Args:
        connection: Current write turn.
        account: New account with its authorized role.
        identity: Link to the provider.
        groups: Verified groups.
        roles: Verified provider roles.
    """
    await connection.execute(insert(accounts).values(account_values(account)))
    await connection.execute(insert(external_identities).values(identity_values(identity)))
    await replace_groups(connection, account.id, groups, roles)


async def replace_groups(
    connection: AsyncConnection, account_id: str, groups: frozenset[str], roles: frozenset[str]
) -> None:
    """Replace the account's groups and role claim values, in the caller's transaction.

    Args:
        connection: The connection, in a transaction.
        account_id: The account.
        groups: Its groups now.
        roles: Its role claim values now.
    """
    for table, names in ((account_groups, groups), (account_roles, roles)):
        await connection.execute(delete(table).where(table.c.account_id == account_id))
        if names:
            await connection.execute(
                insert(table),
                [{"account_id": account_id, "name": name} for name in sorted(names)],
            )
