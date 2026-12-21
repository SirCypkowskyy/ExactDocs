"""Links to identity providers: every write, each in its own transaction."""

from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError

from exactdocs.identity.adapters.driven.sqlite._external._claims import (
    insert_origin,
    replace_groups,
)
from exactdocs.identity.adapters.driven.sqlite._external._identity_rows import (
    as_identity,
    identity_values,
)
from exactdocs.identity.adapters.driven.sqlite._external._reads import ExternalIdentityReads
from exactdocs.identity.adapters.driven.sqlite._snapshots import authorized_role
from exactdocs.identity.adapters.driven.sqlite._stamps import to_stamp
from exactdocs.identity.adapters.driven.sqlite._tables import accounts, external_identities, origin
from exactdocs.identity.models import Account, AccountId, ExternalIdentity, Role, SignInRules
from exactdocs.identity.ports.driven import AttachOutcome, LinkOutcome


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteExternalIdentityRepository(ExternalIdentityReads):
    """Implements ``ports.driven.ExternalIdentityRepository`` (SQLite and PostgreSQL)."""

    async def link(self, identity: ExternalIdentity) -> AttachOutcome:
        """Link an identity to an existing account in one ``INSERT``.

        The primary key (issuer, subject) refuses an identity linked already, the unique
        (account, provider) index a second identity of the provider; which one it was is read
        again afterwards, so the answer holds whatever the dialect's error says.

        Args:
            identity: The identity, its ``account_id`` the account's.

        Returns:
            ``linked``, ``identity_taken`` or ``provider_taken``.
        """
        try:
            async with self.engine.begin() as connection:
                await connection.execute(
                    insert(external_identities).values(identity_values(identity))
                )
        except IntegrityError:
            if await self.get(identity.issuer, identity.subject) is not None:
                return "identity_taken"
            return "provider_taken"
        return "linked"

    async def unlink(self, account_id: AccountId, provider: str) -> bool:
        """Delete the account's identity of a provider, never its origin.

        Args:
            account_id: The account.
            provider: The provider's name.

        Returns:
            ``True`` when a row was deleted.
        """
        statement = delete(external_identities).where(
            external_identities.c.account_id == account_id,
            external_identities.c.provider == provider,
            external_identities.c.linked_at.is_not(None),
        )
        async with self.engine.begin() as connection:
            return (await connection.execute(statement)).rowcount == 1

    async def record_linked_sign_in(self, identity: ExternalIdentity, at: datetime) -> None:
        """Note a sign-in through a linked identity (its times only).

        Args:
            identity: The identity.
            at: When it signed in.
        """
        statement = (
            update(external_identities)
            .where(
                external_identities.c.issuer == identity.issuer,
                external_identities.c.subject == identity.subject,
                external_identities.c.linked_at.is_not(None),
            )
            .values(signed_in_at=to_stamp(at), checked_at=to_stamp(at))
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def create_linked_account(
        self,
        account: Account,
        identity: ExternalIdentity,
        groups: frozenset[str],
        roles: frozenset[str] = frozenset(),
        *,
        role_policy: SignInRules,
    ) -> LinkOutcome:
        """Store the account, its link, its groups and its roles in one transaction.

        The unique username refuses a taken name, the primary key (issuer, subject) a second
        link of the identity; either rolls everything back. Which one it was is read again
        afterwards, so the answer holds whatever the dialect's error says.

        Args:
            account: The new account.
            identity: Its link.
            groups: Its groups.
            roles: Its role claim values.
            role_policy: The configured policy to evaluate during the write.

        Returns:
            The created account, ``username_taken`` or ``already_linked``.
        """
        try:
            async with self.engine.execution_options(begin_immediate=True).begin() as connection:
                authorized = await authorized_role(connection, identity, groups, roles, role_policy)
                account = replace(account, role=authorized)
                await insert_origin(connection, account, identity, groups, roles)
        except IntegrityError:
            if await self.get(identity.issuer, identity.subject) is not None:
                return "already_linked"
            return "username_taken"
        return account

    async def record_check(
        self,
        identity: ExternalIdentity,
        *,
        role_policy: SignInRules,
        groups: frozenset[str],
        roles: frozenset[str] = frozenset(),
    ) -> Role:
        """Store the link's new state, the account's role, groups and roles in one transaction.

        Args:
            identity: The link as it is now.
            role_policy: The configured policy to evaluate during the write.
            groups: The account's groups now.
            roles: The account's role claim values now.

        Returns:
            The role committed with this sign-in.
        """
        values = identity_values(identity)
        del values["issuer"], values["subject"], values["account_id"]
        link = update(external_identities).where(
            external_identities.c.issuer == identity.issuer,
            external_identities.c.subject == identity.subject,
            external_identities.c.account_id == identity.account_id,
        )
        account = update(accounts).where(accounts.c.id == identity.account_id)
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            authorized = await authorized_role(connection, identity, groups, roles, role_policy)
            await connection.execute(link.values(values))
            await connection.execute(account.values(role=authorized.value))
            await replace_groups(connection, identity.account_id, groups, roles)
        return authorized

    async def record_revalidation(
        self,
        claimed: ExternalIdentity,
        checked: ExternalIdentity,
        *,
        role_policy: SignInRules,
        groups: frozenset[str],
        roles: frozenset[str] = frozenset(),
    ) -> bool:
        """Store a successful revalidation, unless the link changed since it was claimed.

        The link's ``UPDATE`` only matches while the row still holds the claimed tokens and
        sign-in, check and access times and the account is not disabled (a compare-and-set, so
        it holds on PostgreSQL under concurrent writers too: the row lock makes a concurrent
        sign-in or revocation either finish first, and the compare then fails, or wait). The
        role, the groups and the roles are written only when it matched, in the same
        transaction.

        Args:
            claimed: The link as ``claim_due`` returned it.
            checked: The link after the check.
            role_policy: The configured policy to evaluate during the write.
            groups: The account's groups now.
            roles: The account's role claim values now.

        Returns:
            ``True`` when stored; ``False`` when the link had changed (nothing is stored).
        """
        values = identity_values(checked)
        del values["issuer"], values["subject"], values["account_id"]
        enabled = (
            select(accounts.c.id)
            .where(accounts.c.id == claimed.account_id, accounts.c.disabled_at.is_(None))
            .exists()
        )
        link = update(external_identities).where(
            external_identities.c.issuer == claimed.issuer,
            external_identities.c.subject == claimed.subject,
            external_identities.c.account_id == claimed.account_id,
            # `==` against None renders `IS NULL`; claimed links hold a token anyway.
            external_identities.c.sealed_tokens == claimed.sealed_tokens,
            external_identities.c.signed_in_at == to_stamp(claimed.signed_in_at),
            external_identities.c.checked_at == to_stamp(claimed.checked_at),
            external_identities.c.access_until == to_stamp(claimed.access_until),
            enabled,
        )
        account = update(accounts).where(accounts.c.id == claimed.account_id)
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            if (await connection.execute(link.values(values))).rowcount != 1:
                return False
            authorized = await authorized_role(connection, checked, groups, roles, role_policy)
            await connection.execute(account.values(role=authorized.value))
            await replace_groups(connection, claimed.account_id, groups, roles)
        return True

    async def revoke(self, account_id: AccountId, now: datetime) -> None:
        """End the account's access now, dropping its sealed tokens and its groups.

        Args:
            account_id: The account.
            now: The current time.
        """
        statement = (
            update(external_identities)
            .where(external_identities.c.account_id == account_id, origin)
            .values(access_until=to_stamp(now), sealed_tokens=None)
        )
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(statement)
            await replace_groups(connection, account_id, frozenset(), frozenset())

    async def forget_tokens(self, account_id: AccountId) -> None:
        """Drop the account's sealed tokens.

        Args:
            account_id: The account.
        """
        statement = (
            update(external_identities)
            .where(external_identities.c.account_id == account_id, origin)
            .values(sealed_tokens=None)
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def claim_due(
        self, now: datetime, *, lease_until: datetime, limit: int
    ) -> list[ExternalIdentity]:
        """Claim due links that hold a token, leasing them until ``lease_until``.

        On PostgreSQL the rows are locked with ``FOR UPDATE SKIP LOCKED`` and leased in the same
        transaction, so concurrent processes claim disjoint links; SQLite has one writer at a
        time (``begin_immediate``).

        Args:
            now: The current time.
            lease_until: Until when the claimed links are not due again.
            limit: The most links to claim.

        Returns:
            The claimed links, as they were before the lease.
        """
        query = (
            select(external_identities)
            .where(
                origin,
                external_identities.c.sealed_tokens.is_not(None),
                external_identities.c.next_check_at <= to_stamp(now),
            )
            .order_by(external_identities.c.next_check_at)
            .limit(limit)
        )
        engine = self.engine
        if engine.dialect.name == "postgresql":
            query = query.with_for_update(skip_locked=True)
        else:
            engine = engine.execution_options(begin_immediate=True)
        async with engine.begin() as connection:
            rows = (await connection.execute(query)).all()
            for row in rows:
                await connection.execute(
                    update(external_identities)
                    .where(
                        external_identities.c.issuer == row.issuer,
                        external_identities.c.subject == row.subject,
                    )
                    .values(next_check_at=to_stamp(lease_until))
                )
        return [as_identity(row) for row in rows]
