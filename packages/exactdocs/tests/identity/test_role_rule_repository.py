"""Adapter contract: the stored role rules and private libraries, in memory and in SQL (#577)."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

import pytest

from databases import SQL_BACKENDS
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.adapters.driven.memory import (
    InMemoryAccountRepository,
    InMemoryExternalIdentityRepository,
    InMemoryPrivateLibraries,
)
from exactdocs.identity.adapters.driven.sqlite import (
    SqlitePrivateLibraries,
    SqliteRoleRuleRepository,
)
from exactdocs.identity.models import (
    Account,
    AccountId,
    Role,
    RoleRule,
    RuleGrant,
    RuleSource,
    Username,
)
from exactdocs.identity.ports import PrivateLibraries, RoleRuleRepository
from role_editors import NOW, Editors, member

AT = datetime(2026, 11, 26, 9, 0, 0, 123456, tzinfo=UTC)


@dataclass(slots=True)
class Stores:
    rules: RoleRuleRepository
    private: PrivateLibraries


@pytest.fixture(params=["memory", *SQL_BACKENDS])
async def stores(request: pytest.FixtureRequest) -> AsyncIterator[Stores]:
    if request.param == "memory":
        externals = InMemoryExternalIdentityRepository(accounts=InMemoryAccountRepository())
        yield Stores(
            rules=externals.role_repository(),
            private=InMemoryPrivateLibraries(),
        )
        return
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
    container = Container.build(Settings())
    async with container.running(jobs=False):
        engine = container.engine
        yield Stores(
            rules=SqliteRoleRuleRepository(engine=engine),
            private=SqlitePrivateLibraries(engine=engine),
        )


def rule(rule_id: str, **changes: Any) -> RoleRule:
    base = RoleRule(
        id=rule_id,
        provider="corp",
        source=RuleSource.GROUP,
        value="writers",
        grant=RuleGrant.CONTRIBUTOR,
        created_by=AccountId("ada"),
        created_at=AT,
    )
    return replace(base, **changes)


async def test_rules_read_back_oldest_first_and_go_once_removed(stores: Stores) -> None:
    first, second = rule("01", libraries=frozenset({"/acme/b", "/acme/a"})), rule("02")
    assert await stores.rules.add(first, recompute=None)
    assert await stores.rules.add(second, recompute=None)

    assert await stores.rules.stored() == [first, second]
    assert await stores.rules.remove("01", recompute=None) == first
    assert await stores.rules.remove("01", recompute=None) is None
    assert await stores.rules.stored() == [second]


async def test_the_same_rule_is_stored_once(stores: Stores) -> None:
    assert await stores.rules.add(rule("01"), recompute=None)

    assert not await stores.rules.add(rule("02"), recompute=None)
    assert await stores.rules.add(rule("03", grant=RuleGrant.ADMIN), recompute=None)
    assert await stores.rules.add(rule("04", libraries=frozenset({"/acme/a"})), recompute=None)
    assert [r.id for r in await stores.rules.stored()] == ["01", "03", "04"]


async def test_libraries_are_private_until_said_otherwise(stores: Stores) -> None:
    await stores.private.set_private("/acme/a", private=True)
    await stores.private.set_private("/acme/a", private=True)
    await stores.private.set_private("/acme/b", private=True)
    await stores.private.set_private("/acme/b", private=False)

    assert await stores.private.private_among({"/acme/a", "/acme/b", "/acme/c"}) == {"/acme/a"}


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
