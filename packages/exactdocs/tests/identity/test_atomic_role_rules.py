"""Rule edits and account roles commit together, even across separate SQL pools (#811)."""

import asyncio
from typing import Any

import pytest
from sqlalchemy import event

from exactdocs.identity.adapters.driven import memory
from exactdocs.identity.errors import NotAnOperatorError
from exactdocs.identity.models import (
    AccountId,
    Role,
)
from exactdocs.identity.use_cases import (
    RuleAdmin,
)
from role_editors import NOW, AccountMap, Editors, grant, member, memory_editors, remove, two_admins


async def race_writers(
    editors: Editors, monkeypatch: pytest.MonkeyPatch, left, right
) -> list[bool]:
    """Stop both callers at the repository boundary, after authorization and rule lookup."""
    gate = asyncio.Barrier(2)
    turns = set()
    stored = editors.first.rules.stored
    assert stored is not None
    original_remove = type(stored).remove
    original_disable = type(editors.second.accounts).set_disabled_at

    async def synchronized_remove(*args, **kwargs):
        await gate.wait()
        return await original_remove(*args, **kwargs)

    async def synchronized_disable(*args, **kwargs):
        await gate.wait()
        return await original_disable(*args, **kwargs)

    monkeypatch.setattr(type(stored), "remove", synchronized_remove)
    monkeypatch.setattr(type(editors.second.accounts), "set_disabled_at", synchronized_disable)

    def observe_lock(conn, _cursor, statement, *_):
        if statement == "BEGIN IMMEDIATE" or "pg_advisory_xact_lock(" in statement:
            turns.add(conn.engine.pool)

    for engine in (editors.engine, editors.other):
        if engine is not None:
            event.listen(engine.sync_engine, "before_cursor_execute", observe_lock)
    async with asyncio.timeout(15):
        outcomes = await asyncio.gather(left(), right())
    if editors.engine is not None:
        # SQLite DELETE alone can serialize writers. Check both pools actually took the turn.
        assert len(turns) == 2
    return list(outcomes)


async def test_memory_role_edits_do_not_yield_to_another_writer() -> None:
    editors = memory_editors()
    tick = asyncio.Event()
    asyncio.get_running_loop().call_soon(tick.set)
    alice, _ = await two_admins(editors)
    assert await remove(editors.first, "alice", alice)
    assert not await editors.second.accounts.set_disabled_at(AccountId("bob"), NOW)
    assert not tick.is_set()


async def test_two_removals_keep_one_rule_and_its_admin(
    editors: Editors, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice, bob = await two_admins(editors)
    outcomes = await race_writers(
        editors,
        monkeypatch,
        lambda: remove(editors.first, "alice", alice),
        lambda: remove(editors.second, "bob", bob),
    )
    assert outcomes.count(True) == 1
    [rule] = await editors.first.rules.in_force()
    [admin] = [a for a in await editors.second.accounts.list_all() if a.is_operator]
    assert admin.id == rule.value
    assert len(editors.log.events) == 3


async def test_disable_and_removal_cannot_take_both_admins(
    editors: Editors, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice, _ = await two_admins(editors)
    outcomes = await race_writers(
        editors,
        monkeypatch,
        lambda: remove(editors.first, "alice", alice),
        lambda: editors.second.accounts.set_disabled_at(AccountId("bob"), NOW),
    )
    assert outcomes.count(True) == 1
    enabled = [
        a for a in await editors.first.accounts.list_all() if not a.is_disabled and a.is_operator
    ]
    assert len(enabled) == 1
    assert (alice in {r.id for r in await editors.second.rules.in_force()}) == (
        enabled[0].id == "alice"
    )


def fail_role_write(editors: Editors) -> None:
    message = "role write failed"
    if editors.engine is None:
        accounts = editors.first.accounts
        assert isinstance(accounts, memory.InMemoryAccountRepository)
        assert isinstance(accounts.accounts, AccountMap)
        accounts.accounts.fail_writes = True
    else:

        @event.listens_for(editors.engine.sync_engine, "before_cursor_execute")
        def fail_update(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
            if statement.startswith("UPDATE ") and " SET role=" in statement:
                raise RuntimeError(message)


async def test_failed_role_write_rolls_back_removal(editors: Editors) -> None:
    alice, bob = await two_admins(editors)
    fail_role_write(editors)
    with pytest.raises(RuntimeError, match="role write failed"):
        await remove(editors.first, "alice", alice)
    assert {r.id for r in await editors.second.rules.in_force()} == {alice, bob}
    assert all(a.is_operator for a in await editors.second.accounts.list_all())
    assert len(editors.log.events) == 2


async def test_failed_role_write_rolls_back_addition(editors: Editors) -> None:
    await member(editors, "alice", Role.ADMIN)
    alice = await grant(editors.first, "alice")
    await member(editors, "bob", Role.USER)
    fail_role_write(editors)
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
