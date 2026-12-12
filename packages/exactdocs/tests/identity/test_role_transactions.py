"""Interleave a real PostgreSQL removal between a role decision and its write."""

import asyncio
from dataclasses import replace

import pytest
from sqlalchemy import event

from exactdocs.identity.models import AccountId, Role, SignInRules, Username
from integration import POSTGRES
from role_editors import NOW, POLICY, Editors, remove, two_admins


async def race_removal(editors: Editors, rule: str, write) -> bool:
    """Pause just before the first account mutation, after the role snapshot was read.

    The competing removal either commits or waits on this transaction's advisory lock.
    With the lock missing it always commits before the paused write resumes. No sleep
    duration or statement-count assertion decides the outcome.
    """
    assert editors.engine is not None
    paused = asyncio.Event()
    finished = asyncio.Event()

    async def wait_for_removal(driver):
        paused.set()
        async with driver.cursor() as cursor:
            while not finished.is_set():
                await cursor.execute(
                    "SELECT EXISTS (SELECT FROM pg_locks WHERE locktype = 'advisory' "
                    "AND NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))"
                )
                if (await cursor.fetchone())[0]:
                    return
                await asyncio.sleep(0.005)

    def intercept(connection, _cursor, statement, *_):
        if not paused.is_set() and statement.startswith(
            ("UPDATE identity_accounts ", "INSERT INTO identity_accounts ")
        ):
            connection.connection.run_async(wait_for_removal)

    async def competing_removal():
        await paused.wait()
        try:
            return await remove(editors.second, "bob", rule)
        finally:
            finished.set()

    engine = editors.engine.sync_engine
    event.listen(engine, "before_cursor_execute", intercept)
    try:
        async with asyncio.timeout(12):
            _, removed = await asyncio.gather(write(), competing_removal())
            return removed
    finally:
        event.remove(engine, "before_cursor_execute", intercept)


@pytest.mark.parametrize("editors", [pytest.param("postgres", marks=POSTGRES)], indirect=True)
@pytest.mark.parametrize("operation", ["record_check", "record_revalidation", "set_disabled_at"])
async def test_demotions_serialize_with_removal(editors: Editors, operation: str) -> None:
    _, bob = await two_admins(editors)
    alice = AccountId("alice")
    link = await editors.externals.get_for_account(alice)
    assert link
    policy = SignInRules(configured=(), policies={"corp": POLICY})

    async def demote():
        if operation == "record_check":
            assert (
                await editors.externals.record_check(link, role_policy=policy, groups=frozenset())
                is Role.USER
            )
        elif operation == "record_revalidation":
            assert await editors.externals.record_revalidation(
                link, link, role_policy=policy, groups=frozenset()
            )
        else:
            assert await editors.first.accounts.set_disabled_at(alice, NOW)

    removed = await race_removal(editors, bob, demote)
    admins = [
        a.id for a in await editors.first.accounts.list_all() if a.is_operator and not a.is_disabled
    ]
    assert admins == ["bob"]
    assert not removed


@pytest.mark.parametrize("editors", [pytest.param("postgres", marks=POSTGRES)], indirect=True)
async def test_create_linked_account_serializes_with_removal(editors: Editors) -> None:
    _, bob = await two_admins(editors)
    alice = await editors.first.accounts.get_by_id(AccountId("alice"))
    link = await editors.externals.get_for_account(AccountId("alice"))
    assert alice
    assert link
    new = replace(alice, id=AccountId("new"), username=Username("new"), role=Role.USER)
    origin = replace(link, account_id=new.id, subject="new")

    async def insert():
        return await editors.externals.create_linked_account(
            new,
            origin,
            frozenset({"bob"}),
            role_policy=SignInRules(configured=(), policies={"corp": POLICY}),
        )

    assert await race_removal(editors, bob, insert)
    stored = await editors.second.accounts.get_by_id(new.id)
    assert stored
    assert stored.role is Role.USER
