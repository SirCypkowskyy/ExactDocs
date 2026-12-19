"""The SQL identity stores write each change in one transaction: a failure part-way keeps none.

Each test breaks one statement of a write that runs several, as a lost connection or a full disk
would, and checks that the statements before it were rolled back too. The role rule writes have
their own cases in ``test_atomic_role_rules.py``.
"""

from collections.abc import AsyncIterator, Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine

from databases import SQL_BACKENDS
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.adapters.driven.sqlite import (
    SqliteAccountRepository,
    SqliteExternalIdentityRepository,
    SqliteFailedSignInLog,
    SqliteLibraryGrantRepository,
    SqlitePrivateLibraries,
    SqliteSignInAttemptRepository,
)
from exactdocs.identity.constants import REMEMBER_SIGN_INS_FOR
from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalIdentity,
    LibraryGrant,
    LibraryRole,
    Role,
    SignInAttempt,
    SignInRules,
    SubjectKind,
    Username,
)

ISSUER = "https://idp.example.com"
NOW = datetime(2026, 12, 19, 9, 0, 0, 123456, tzinfo=UTC)
LIBRARY = "/acme/payments"
BROKEN = "the database went away"


@dataclass(slots=True)
class Stores:
    engine: AsyncEngine
    accounts: SqliteAccountRepository
    externals: SqliteExternalIdentityRepository
    attempts: SqliteSignInAttemptRepository
    grants: SqliteLibraryGrantRepository
    private: SqlitePrivateLibraries
    failures: SqliteFailedSignInLog


@pytest.fixture(params=SQL_BACKENDS)
async def stores(request: pytest.FixtureRequest) -> AsyncIterator[Stores]:
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
    container = Container.build(Settings())
    async with container.running(jobs=False):
        engine = container.engine
        yield Stores(
            engine=engine,
            accounts=SqliteAccountRepository(engine=engine),
            externals=SqliteExternalIdentityRepository(engine=engine),
            attempts=SqliteSignInAttemptRepository(engine=engine),
            grants=SqliteLibraryGrantRepository(engine=engine),
            private=SqlitePrivateLibraries(engine=engine),
            failures=SqliteFailedSignInLog(engine=engine),
        )


@contextmanager
def failing(
    engine: AsyncEngine, matches: Callable[[str], bool], *, after: int = 0
) -> Generator[None]:
    """Make the statements that ``matches`` fail once ``after`` of them went through.

    Args:
        engine: The database whose statements to watch.
        matches: Which statements, by their SQL text.
        after: How many matching statements still run first.

    Yields:
        Nothing: the statements fail until the block ends.
    """
    passed = 0

    def fail(_connection: Any, _cursor: Any, statement: str, *_: Any) -> None:
        nonlocal passed
        if matches(statement):
            if passed >= after:
                raise RuntimeError(BROKEN)
            passed += 1

    event.listen(engine.sync_engine, "before_cursor_execute", fail)
    try:
        yield
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", fail)


def starting(prefix: str) -> Callable[[str], bool]:
    """Match the statements whose SQL starts with ``prefix``."""
    return lambda statement: statement.startswith(prefix)


def account(name: str) -> Account:
    return Account(
        id=AccountId(f"id-{name}"),
        username=Username(name),
        password_hash=None,
        role=Role.USER,
        created_at=NOW,
    )


def link(subject: str, account_id: str, **changes: Any) -> ExternalIdentity:
    identity = ExternalIdentity(
        issuer=ISSUER,
        subject=subject,
        account_id=AccountId(account_id),
        provider="corp",
        sealed_tokens="sealed",
        signed_in_at=NOW,
        checked_at=NOW,
        next_check_at=NOW - timedelta(minutes=1),
        access_until=NOW + timedelta(hours=25),
    )
    return replace(identity, **changes)


def checked(identity: ExternalIdentity) -> ExternalIdentity:
    later = NOW + timedelta(hours=2)
    return replace(
        identity,
        sealed_tokens="rotated",
        checked_at=later,
        next_check_at=later + timedelta(hours=1),
        access_until=later + timedelta(hours=25),
    )


async def linked_alice(stores: Stores) -> Account:
    alice = account("alice")
    outcome = await stores.externals.create_linked_account(
        alice, link("u-1", alice.id), frozenset({"a"}), role_policy=SignInRules(fixed=alice.role)
    )
    assert outcome == alice
    return alice


async def role_of(stores: Stores, account_id: AccountId) -> Role:
    found = await stores.accounts.get_by_id(account_id)
    assert found is not None
    return found.role


GROUP_INSERT = starting("INSERT INTO identity_account_groups")
GROUP_DELETE = starting("DELETE FROM identity_account_groups")


async def test_a_new_linked_account_whose_groups_fail_is_not_stored(stores: Stores) -> None:
    alice = account("alice")
    with failing(stores.engine, GROUP_INSERT), pytest.raises(RuntimeError, match=BROKEN):
        await stores.externals.create_linked_account(
            alice, link("u-1", alice.id), frozenset({"a"}), role_policy=SignInRules(fixed=Role.USER)
        )

    assert await stores.accounts.get(Username("alice")) is None
    assert await stores.externals.get(ISSUER, "u-1") is None
    assert (
        await stores.externals.create_linked_account(
            alice, link("u-1", alice.id), frozenset({"a"}), role_policy=SignInRules(fixed=Role.USER)
        )
        == alice
    )


async def test_a_check_whose_groups_fail_keeps_the_link_and_the_role(stores: Stores) -> None:
    alice = await linked_alice(stores)
    with failing(stores.engine, GROUP_INSERT), pytest.raises(RuntimeError, match=BROKEN):
        await stores.externals.record_check(
            checked(link("u-1", alice.id)),
            role_policy=SignInRules(fixed=Role.ADMIN),
            groups=frozenset({"b"}),
        )

    assert await stores.externals.get(ISSUER, "u-1") == link("u-1", alice.id)
    assert await role_of(stores, alice.id) is Role.USER
    assert await stores.externals.groups_of(alice.id) == {"a"}


async def test_a_revalidation_whose_groups_fail_can_be_stored_again(stores: Stores) -> None:
    alice = await linked_alice(stores)
    (claimed,) = await stores.externals.claim_due(
        NOW, lease_until=NOW + timedelta(minutes=10), limit=1
    )
    leased = await stores.externals.get(ISSUER, "u-1")

    with failing(stores.engine, GROUP_INSERT), pytest.raises(RuntimeError, match=BROKEN):
        await stores.externals.record_revalidation(
            claimed,
            checked(claimed),
            role_policy=SignInRules(fixed=Role.ADMIN),
            groups=frozenset({"b"}),
        )

    assert await stores.externals.get(ISSUER, "u-1") == leased
    assert await role_of(stores, alice.id) is Role.USER
    assert await stores.externals.groups_of(alice.id) == {"a"}
    assert await stores.externals.record_revalidation(
        claimed, checked(claimed), role_policy=SignInRules(fixed=Role.ADMIN), groups=frozenset()
    )


async def test_a_revocation_whose_groups_fail_keeps_the_access(stores: Stores) -> None:
    alice = await linked_alice(stores)
    with failing(stores.engine, GROUP_DELETE), pytest.raises(RuntimeError, match=BROKEN):
        await stores.externals.revoke(alice.id, NOW)

    assert await stores.externals.get(ISSUER, "u-1") == link("u-1", alice.id)
    assert await stores.externals.groups_of(alice.id) == {"a"}


async def test_a_claim_whose_second_lease_fails_leases_nothing(stores: Stores) -> None:
    for name in ("ada", "bob"):
        person = account(name)
        await stores.externals.create_linked_account(
            person,
            link(f"u-{name}", person.id),
            frozenset(),
            role_policy=SignInRules(fixed=person.role),
        )
    lease = starting("UPDATE identity_external_identities")

    with failing(stores.engine, lease, after=1), pytest.raises(RuntimeError, match=BROKEN):
        await stores.externals.claim_due(NOW, lease_until=NOW + timedelta(minutes=10), limit=2)

    again = await stores.externals.claim_due(NOW, lease_until=NOW + timedelta(minutes=10), limit=2)
    assert sorted(identity.subject for identity in again) == ["u-ada", "u-bob"]


def grant(role: LibraryRole, subject: str = "bob") -> LibraryGrant:
    return LibraryGrant(library=LIBRARY, kind=SubjectKind.USER, subject=subject, role=role)


GRANT_INSERT = starting("INSERT INTO identity_library_grants")


async def test_a_replacement_grant_that_fails_keeps_the_grant_before(stores: Stores) -> None:
    await stores.grants.put(grant(LibraryRole.VIEWER))
    with failing(stores.engine, GRANT_INSERT), pytest.raises(RuntimeError, match=BROKEN):
        await stores.grants.put(grant(LibraryRole.CONTRIBUTOR))

    assert await stores.grants.for_library(LIBRARY) == [grant(LibraryRole.VIEWER)]


async def test_a_claim_that_fails_keeps_every_grant_before(stores: Stores) -> None:
    await stores.grants.put(grant(LibraryRole.VIEWER))
    await stores.grants.put(grant(LibraryRole.ADMIN, "cat"))
    with failing(stores.engine, GRANT_INSERT), pytest.raises(RuntimeError, match=BROKEN):
        await stores.grants.claim(LIBRARY, AccountId("dan"))

    assert await stores.grants.for_library(LIBRARY) == [
        grant(LibraryRole.VIEWER),
        grant(LibraryRole.ADMIN, "cat"),
    ]


async def test_a_transfer_that_fails_keeps_the_creator(stores: Stores) -> None:
    await stores.grants.claim(LIBRARY, AccountId("ada"))
    await stores.grants.put(grant(LibraryRole.VIEWER))
    with failing(stores.engine, GRANT_INSERT), pytest.raises(RuntimeError, match=BROKEN):
        await stores.grants.transfer(LIBRARY, AccountId("bob"))

    assert await stores.grants.for_library(LIBRARY) == [
        grant(LibraryRole.CREATOR, "ada"),
        grant(LibraryRole.VIEWER),
    ]


async def test_marking_a_private_library_again_keeps_it_private_when_it_fails(
    stores: Stores,
) -> None:
    await stores.private.set_private(LIBRARY, private=True)
    insert = starting("INSERT INTO identity_private_libraries")
    with failing(stores.engine, insert), pytest.raises(RuntimeError, match=BROKEN):
        await stores.private.set_private(LIBRARY, private=True)

    assert await stores.private.private_among({LIBRARY}) == {LIBRARY}


def attempt(binding: str, started: datetime) -> SignInAttempt:
    return SignInAttempt(
        binding_hash=binding,
        provider="corp",
        state=f"state-{binding}",
        nonce=f"nonce-{binding}",
        code_verifier="v" * 64,
        return_to="/libraries",
        created_at=started,
    )


async def test_an_attempt_that_fails_prunes_nothing(stores: Stores) -> None:
    old = attempt("old", NOW - timedelta(minutes=11))
    await stores.attempts.add(old, expired_before=old.created_at)
    insert = starting("INSERT INTO identity_sign_in_attempts")
    with failing(stores.engine, insert), pytest.raises(RuntimeError, match=BROKEN):
        await stores.attempts.add(attempt("new", NOW), expired_before=NOW - timedelta(minutes=10))

    assert await stores.attempts.take("old") == old
    assert await stores.attempts.take("new") is None


def pruning(delete: str) -> Callable[[str], bool]:
    """Match a prune: the ``DELETE`` that starts with ``delete``, of the keys a subquery selects."""
    return lambda statement: statement.startswith(delete) and "SELECT" in statement


async def test_a_charge_whose_prune_fails_counts_nothing(stores: Stores) -> None:
    await stores.failures.charge(["address:a"], NOW)
    with (
        failing(stores.engine, pruning("DELETE FROM identity_failed_sign_ins ")),
        pytest.raises(RuntimeError, match=BROKEN),
    ):
        await stores.failures.charge(["address:a", "username:ada"], NOW + timedelta(hours=2))

    record = await stores.failures.get("address:a")
    assert record is not None
    assert (record.count, record.last_at) == (1, NOW)
    assert await stores.failures.get("username:ada") is None


async def test_a_sign_in_whose_prune_fails_keeps_the_one_remembered_before(stores: Stores) -> None:
    key = "ada@address:a"
    await stores.failures.remember_sign_in(key, NOW)
    with (
        failing(stores.engine, pruning("DELETE FROM identity_known_sign_ins ")),
        pytest.raises(RuntimeError, match=BROKEN),
    ):
        await stores.failures.remember_sign_in(key, NOW + timedelta(seconds=1))

    # Only the first sign-in is remembered: it has just run out at NOW + REMEMBER_SIGN_INS_FOR.
    assert await stores.failures.signed_in_before(key, NOW + timedelta(seconds=1))
    assert not await stores.failures.signed_in_before(key, NOW + REMEMBER_SIGN_INS_FOR)
