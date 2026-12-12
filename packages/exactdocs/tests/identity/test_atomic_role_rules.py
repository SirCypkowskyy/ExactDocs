"""Rule edits and account roles commit together, even across separate SQL pools (#811)."""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine

from databases import SQL_BACKENDS
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.database import open_database
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.adapters.driven import memory
from exactdocs.identity.adapters.driven.sqlite import (
    SqliteAccountRepository,
    SqliteExternalIdentityRepository,
    SqliteRoleRuleRepository,
)
from exactdocs.identity.dtos import AddRoleRuleCommand, RemoveRoleRuleCommand
from exactdocs.identity.errors import LastOperatorError, NotAnOperatorError
from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalIdentity,
    Role,
    RoleRule,
    RuleGrant,
    RuleSource,
    SignInPolicy,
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


@dataclass
class Editors:
    first: RuleAdmin
    second: RuleAdmin
    log: memory.InMemoryAccessLog
    externals: memory.InMemoryExternalIdentityRepository | SqliteExternalIdentityRepository
    engine: AsyncEngine | None = None


def sql_editor(engine: AsyncEngine, log: memory.InMemoryAccessLog) -> RuleAdmin:
    return RuleAdmin(
        accounts=SqliteAccountRepository(engine=engine),
        rules=RoleRules(policies={"corp": POLICY}, stored=SqliteRoleRuleRepository(engine=engine)),
        log=log,
        clock=SystemClock(),
    )


@pytest.fixture(params=["memory", *SQL_BACKENDS])
async def editors(request: pytest.FixtureRequest) -> AsyncIterator[Editors]:
    log = memory.InMemoryAccessLog()
    if request.param == "memory":
        accounts = memory.InMemoryAccountRepository()
        externals = memory.InMemoryExternalIdentityRepository(accounts=accounts)
        admin = RuleAdmin(
            accounts=accounts,
            rules=RoleRules(
                policies={"corp": POLICY},
                stored=memory.InMemoryRoleRuleRepository(externals=externals),
            ),
            log=log,
            clock=SystemClock(),
        )
        yield Editors(admin, admin, log, externals)
        return
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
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
        await editors.externals.create_linked_account(account, link, frozenset({name})) == "created"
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


async def test_two_removals_keep_one_rule_and_its_admin(editors: Editors) -> None:
    alice, bob = await two_admins(editors)
    outcomes = await asyncio.gather(
        remove(editors.first, "alice", alice), remove(editors.second, "bob", bob)
    )
    assert outcomes.count(True) == 1
    [rule] = await editors.first.rules.in_force()
    [admin] = [a for a in await editors.second.accounts.list_all() if a.is_operator]
    assert admin.id == rule.value
    assert len(editors.log.events) == 3


async def test_disable_and_removal_cannot_take_both_admins(editors: Editors) -> None:
    alice, _ = await two_admins(editors)
    outcomes = await asyncio.gather(
        remove(editors.first, "alice", alice),
        editors.second.accounts.set_disabled_at(AccountId("bob"), NOW),
    )
    assert outcomes.count(True) == 1
    enabled = [
        a for a in await editors.first.accounts.list_all() if not a.is_disabled and a.is_operator
    ]
    assert len(enabled) == 1
    assert (alice in {r.id for r in await editors.second.rules.in_force()}) == (
        enabled[0].id == "alice"
    )


def fail_role_write(editors: Editors, monkeypatch: pytest.MonkeyPatch) -> None:
    message = "role write failed"
    if editors.engine is None:

        def fail_replace(account: Any, **changes: Any) -> Any:
            if isinstance(account, Account) and changes.get("role") is not account.role:
                raise RuntimeError(message)
            return replace(account, **changes)

        monkeypatch.setattr(memory, "replace", fail_replace)
    else:

        @event.listens_for(editors.engine.sync_engine, "before_cursor_execute")
        def fail_update(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
            if statement.startswith("UPDATE ") and " SET role=" in statement:
                raise RuntimeError(message)


async def test_failed_role_write_rolls_back_removal(
    editors: Editors, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice, bob = await two_admins(editors)
    fail_role_write(editors, monkeypatch)
    with pytest.raises(RuntimeError, match="role write failed"):
        await remove(editors.first, "alice", alice)
    assert {r.id for r in await editors.second.rules.in_force()} == {alice, bob}
    assert all(a.is_operator for a in await editors.second.accounts.list_all())
    assert len(editors.log.events) == 2


async def test_failed_role_write_rolls_back_addition(
    editors: Editors, monkeypatch: pytest.MonkeyPatch
) -> None:
    await member(editors, "alice", Role.ADMIN)
    alice = await grant(editors.first, "alice")
    await member(editors, "bob", Role.USER)
    fail_role_write(editors, monkeypatch)
    with pytest.raises(RuntimeError, match="role write failed"):
        await grant(editors.first, "bob")
    assert [r.id for r in await editors.second.rules.in_force()] == [alice]
    assert [a.role for a in await editors.second.accounts.list_all()] == [Role.ADMIN, Role.USER]
    assert len(editors.log.events) == 1


async def test_access_log_failure_reaches_caller_after_commit(
    editors: Editors, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice, bob = await two_admins(editors)
    message = "log unavailable"

    async def unavailable(*_: Any) -> None:
        await asyncio.sleep(0)
        raise RuntimeError(message)

    monkeypatch.setattr(memory.InMemoryAccessLog, "record", unavailable)
    with pytest.raises(RuntimeError, match=message):
        await remove(editors.first, "alice", alice)
    assert [r.id for r in await editors.second.rules.in_force()] == [bob]
    assert [a.role for a in await editors.second.accounts.list_all()] == [Role.USER, Role.ADMIN]


async def test_role_write_only_touches_origin_accounts(editors: Editors) -> None:
    await member(editors, "alice", Role.USER)
    local = Account(
        id=AccountId("bob"),
        username=Username("bob"),
        password_hash="hash",
        role=Role.USER,
        created_at=NOW,
    )
    await editors.first.accounts.add(local)
    stored = editors.first.rules.stored
    assert stored is not None
    rule = RoleRule(
        id="rule",
        provider="corp",
        source=RuleSource.GROUP,
        value="alice",
        grant=RuleGrant.INSTANCE_ADMIN,
    )
    assert await stored.add(
        rule, recompute=lambda *_: {AccountId("alice"): Role.ADMIN, local.id: Role.ADMIN}
    )
    assert [a.role for a in await editors.second.accounts.list_all()] == [Role.ADMIN, Role.USER]


async def test_operator_disabled_before_write_cannot_add_a_rule(
    editors: Editors, monkeypatch: pytest.MonkeyPatch
) -> None:
    await two_admins(editors)
    operator = RuleAdmin.operator

    async def disable_after_check(admin: RuleAdmin, caller_id: str) -> AccountId:
        actor = await operator(admin, caller_id)
        assert await editors.second.accounts.set_disabled_at(actor, NOW)
        return actor

    monkeypatch.setattr(RuleAdmin, "operator", disable_after_check)
    with pytest.raises(NotAnOperatorError):
        await grant(editors.first, "third")
    assert {r.value for r in await editors.second.rules.in_force()} == {"alice", "bob"}
    assert len(editors.log.events) == 2
