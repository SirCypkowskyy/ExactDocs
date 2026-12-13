"""A provider answer can outlive a role edit. The write must see the latest rules."""

from datetime import timedelta
from typing import Any

import pytest

from exactdocs.identity.adapters.driven import memory
from exactdocs.identity.dtos import FinishExternalSignInCommand, StartExternalSignInCommand
from exactdocs.identity.errors import LastOperatorError
from exactdocs.identity.models import AccountId, Role
from exactdocs.identity.module import IdentityModule
from role_editors import NOW, POLICY, Editors, grant, member, remove, two_admins
from role_provider import Box, Clock, Hasher, Provider


def login(editors: Editors, name: str, *groups: str) -> IdentityModule:
    provider = Provider()
    provider.add("bob", groups=frozenset({"bob"}))
    provider.add(name, groups=frozenset(groups))
    return IdentityModule.build(
        repository=editors.first.accounts,
        sessions=memory.InMemorySessionRepository(),
        tokens=memory.InMemoryTokenRepository(),
        hasher=Hasher(),
        failures=memory.InMemoryFailedSignInLog(),
        externals=editors.externals,
        library_grants=memory.InMemoryLibraryGrantRepository(),
        access_log=editors.log,
        attempts=memory.InMemorySignInAttemptRepository(),
        box=Box(),
        clock=Clock(at=NOW + timedelta(hours=2)),
        providers={"corp": provider},
        policies={"corp": POLICY},
        preferences=memory.InMemoryPreferencesRepository(),
        role_rules=editors.first.rules.stored,
    )


async def sign_in(identity: IdentityModule) -> str:
    start = await identity.start_external_sign_in(
        StartExternalSignInCommand(provider="corp", return_to="/")
    )
    result = await identity.finish_external_sign_in(
        FinishExternalSignInCommand(
            provider="corp",
            binding=start.binding,
            state=start.redirect_url.rsplit("=", 1)[-1],
            code="code",
        )
    )
    assert result.session
    return result.session.account.role


@pytest.mark.parametrize(
    "operation", ["record_check", "record_revalidation", "create_linked_account"]
)
async def test_a_removed_rule_cannot_be_restored_by_an_earlier_sign_in(
    editors: Editors, operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    alice, _ = await two_admins(editors)
    name = "new" if operation == "create_linked_account" else "alice"
    identity = login(editors, name, "alice")
    original = getattr(type(editors.externals), operation)
    removed = False

    async def remove_before_write(repo: Any, link: Any, *args: Any, **kwargs: Any):
        nonlocal removed
        if not removed and (operation == "create_linked_account" or link.subject == name):
            removed = await remove(editors.second, "bob", alice)
        return await original(repo, link, *args, **kwargs)

    monkeypatch.setattr(type(editors.externals), operation, remove_before_write)
    if operation == "record_revalidation":
        assert (await identity.revalidate_external_accounts()).extended == 2
    else:
        assert await sign_in(identity) == "user"
    assert removed
    account = next(a for a in await editors.second.accounts.list_all() if a.username.value == name)
    assert account.role is Role.USER


async def test_a_promotion_before_sign_in_writes_must_keep_the_new_last_admin(
    editors: Editors, monkeypatch: pytest.MonkeyPatch
) -> None:
    await member(editors, "alice", Role.ADMIN)
    alice = await grant(editors.first, "alice")
    await member(editors, "bob", Role.USER)
    identity = login(editors, "bob", "bob")
    original = type(editors.externals).record_check

    async def transfer_before_write(*args: Any, **kwargs: Any):
        await grant(editors.second, "bob")
        assert await remove(editors.second, "alice", alice)
        return await original(*args, **kwargs)

    monkeypatch.setattr(type(editors.externals), "record_check", transfer_before_write)
    assert await sign_in(identity) == "admin"
    [admin] = [
        a for a in await editors.second.accounts.list_all() if a.is_operator and not a.is_disabled
    ]
    assert admin.id == AccountId("bob")


@pytest.mark.parametrize("operation", ["sign-in", "revalidation"])
async def test_lost_membership_ends_access_without_demoting_the_last_admin(
    editors: Editors, operation: str
) -> None:
    await member(editors, "alice", Role.ADMIN)
    await grant(editors.first, "alice")
    identity = login(editors, "alice")
    if operation == "sign-in":
        with pytest.raises(LastOperatorError):
            await sign_in(identity)
    else:
        assert (await identity.revalidate_external_accounts()).revoked == 1
    [admin] = await editors.second.accounts.list_all()
    assert admin.is_operator
    assert not admin.is_disabled
    link = await editors.externals.get_for_account(admin.id)
    assert link
    assert link.sealed_tokens is None
    assert link.access_until == NOW + timedelta(hours=2)
