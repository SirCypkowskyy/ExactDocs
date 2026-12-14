"""Shared account, provider and connection fixtures for identity write races."""

from collections import UserDict
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from databases import SQL_BACKENDS
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import open_database
from exactdocs.identity.adapters.driven import memory
from exactdocs.identity.adapters.driven.sqlite import (
    SqliteAccountRepository,
    SqliteExternalIdentityRepository,
    SqliteRoleRuleRepository,
)
from exactdocs.identity.dtos import AddRoleRuleCommand, RemoveRoleRuleCommand
from exactdocs.identity.errors import LastOperatorError
from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalIdentity,
    Role,
    SignInPolicy,
    SignInRules,
    Username,
)
from exactdocs.identity.use_cases import (
    AddRoleRuleUseCase,
    RemoveRoleRuleUseCase,
    RoleRules,
    RuleAdmin,
)
from exactdocs_kernel.clock import SystemClock

NOW = datetime(2026, 12, 12, tzinfo=UTC)
POLICY = SignInPolicy(
    name="corp",
    display_name="Corp",
    allow_any_user=True,
    revalidate_every=timedelta(hours=1),
    grace=timedelta(days=1),
)


class AccountMap(UserDict[Username, Account]):
    """Inject a storage failure at the boundary of the staged account batch."""

    fail_writes = False

    def update(self, *args, **kwargs):
        if self.fail_writes:
            message = "role write failed"
            raise RuntimeError(message)
        super().update(*args, **kwargs)


@dataclass
class Editors:
    first: RuleAdmin
    second: RuleAdmin
    log: memory.InMemoryAccessLog
    externals: memory.InMemoryExternalIdentityRepository | SqliteExternalIdentityRepository
    engine: AsyncEngine | None = None
    other: AsyncEngine | None = None


def sql_editor(engine: AsyncEngine, log: memory.InMemoryAccessLog) -> RuleAdmin:
    return RuleAdmin(
        accounts=SqliteAccountRepository(engine=engine),
        rules=RoleRules(policies={"corp": POLICY}, stored=SqliteRoleRuleRepository(engine=engine)),
        log=log,
        clock=SystemClock(),
    )


def memory_editors() -> Editors:
    log = memory.InMemoryAccessLog()
    accounts = memory.InMemoryAccountRepository(accounts=AccountMap())
    externals = memory.InMemoryExternalIdentityRepository(accounts=accounts)
    admin = RuleAdmin(
        accounts=accounts,
        rules=RoleRules(
            policies={"corp": POLICY},
            stored=externals.role_repository,
        ),
        log=log,
        clock=SystemClock(),
    )
    return Editors(admin, replace(admin), log, externals)


@pytest.fixture(params=["memory", *SQL_BACKENDS])
async def editors(request: pytest.FixtureRequest) -> AsyncIterator[Editors]:
    if request.param == "memory":
        yield memory_editors()
        return
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
    log = memory.InMemoryAccessLog()
    container = Container.build(Settings())
    async with container.running(jobs=False):
        other = open_database(Settings())
        try:
            yield Editors(
                sql_editor(container.engine, log),
                sql_editor(other, log),
                log,
                SqliteExternalIdentityRepository(engine=container.engine),
                container.engine,
                other,
            )
        finally:
            await other.dispose()


async def member(editors: Editors, name: str, role: Role) -> None:
    account = Account(
        id=AccountId(name), username=Username(name), role=role, created_at=NOW, password_hash=None
    )
    link = ExternalIdentity(
        issuer="https://idp.example.com",
        subject=name,
        account_id=account.id,
        provider="corp",
        sealed_tokens="sealed",
        signed_in_at=NOW,
        checked_at=NOW,
        next_check_at=NOW + timedelta(hours=1),
        access_until=NOW + timedelta(hours=25),
    )
    assert (
        await editors.externals.create_linked_account(
            account, link, frozenset({name}), role_policy=SignInRules(fixed=account.role)
        )
        == account
    )


async def grant(admin: RuleAdmin, group: str) -> str:
    added = await AddRoleRuleUseCase(admin=admin)(
        AddRoleRuleCommand(
            caller_id="alice", provider="corp", source="group", value=group, grant="instance_admin"
        )
    )
    return added.id


async def remove(admin: RuleAdmin, caller: str, rule_id: str) -> bool:
    try:
        await RemoveRoleRuleUseCase(admin=admin)(
            RemoveRoleRuleCommand(caller_id=caller, rule_id=rule_id)
        )
    except LastOperatorError:
        return False
    return True


async def two_admins(editors: Editors) -> tuple[str, str]:
    await member(editors, "alice", Role.ADMIN)
    await member(editors, "bob", Role.USER)
    return await grant(editors.first, "alice"), await grant(editors.first, "bob")
