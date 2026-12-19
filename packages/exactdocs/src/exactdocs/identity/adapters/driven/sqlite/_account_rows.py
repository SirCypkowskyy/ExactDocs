"""An ``accounts`` row and the account it stores."""

from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from exactdocs.identity.adapters.driven.sqlite._stamps import (
    from_optional_stamp,
    to_optional_stamp,
    to_stamp,
)
from exactdocs.identity.models import Account, AccountId, Role, Username


def account_values(account: Account) -> dict[str, Any]:
    """Return the ``accounts`` row of a further account.

    Args:
        account: The account.

    Returns:
        Its column values.
    """
    return {
        "id": account.id,
        "username": account.username.value,
        "password_hash": account.password_hash,
        "role": account.role.value,
        "created_at": account.created_at.isoformat(),
        "disabled_at": None if account.disabled_at is None else to_stamp(account.disabled_at),
        "last_active_at": to_optional_stamp(account.last_active_at),
    }


def as_account(row: Row[Any]) -> Account:
    """Map an ``accounts`` row to its entity.

    Args:
        row: The row.

    Returns:
        The account.
    """
    return Account(
        id=AccountId(row.id),
        username=Username(row.username),
        password_hash=row.password_hash,
        role=Role(row.role),
        created_at=datetime.fromisoformat(row.created_at),
        disabled_at=None if row.disabled_at is None else datetime.fromisoformat(row.disabled_at),
        last_active_at=from_optional_stamp(row.last_active_at),
    )
