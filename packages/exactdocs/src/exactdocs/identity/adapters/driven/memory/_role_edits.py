"""Read and change the accounts' roles in one turn, for sign-ins and rule edits."""

from collections.abc import Mapping
from dataclasses import replace

from exactdocs.identity.adapters.driven.memory._accounts._users import InMemoryAccountRepository
from exactdocs.identity.models import Account, AccountId, Role


def current_accounts(store: InMemoryAccountRepository) -> tuple[Account, ...]:
    """Read all accounts without yielding the current turn.

    Args:
        store: The account repository shared by both writers.

    Returns:
        A snapshot of immutable accounts.
    """
    return tuple(store.accounts.values())


def apply_roles(store: InMemoryAccountRepository, roles: Mapping[AccountId, Role]) -> None:
    """Stage the whole batch before publishing any account changes.

    Args:
        store: The account repository shared by both writers.
        roles: Approved replacements.
    """
    updates = {
        name: replace(account, role=roles[account.id])
        for name, account in store.accounts.items()
        if account.id in roles and account.role is not roles[account.id]
    }
    store.accounts.update(updates)
