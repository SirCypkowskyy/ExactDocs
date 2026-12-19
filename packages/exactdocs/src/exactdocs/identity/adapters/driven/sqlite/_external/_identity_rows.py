"""An ``external_identities`` row and the link it stores."""

from datetime import datetime
from typing import Any

from sqlalchemy.engine import Row

from exactdocs.identity.adapters.driven.sqlite._stamps import from_optional_stamp, to_stamp
from exactdocs.identity.models import AccountId, ExternalIdentity


def identity_values(identity: ExternalIdentity) -> dict[str, Any]:
    """Return the ``external_identities`` row of a link.

    Args:
        identity: The link.

    Returns:
        Its column values.
    """
    return {
        "issuer": identity.issuer,
        "subject": identity.subject,
        "account_id": identity.account_id,
        "provider": identity.provider,
        "sealed_tokens": identity.sealed_tokens,
        "signed_in_at": to_stamp(identity.signed_in_at),
        "checked_at": to_stamp(identity.checked_at),
        "next_check_at": to_stamp(identity.next_check_at),
        "access_until": to_stamp(identity.access_until),
        "linked_at": None if identity.linked_at is None else to_stamp(identity.linked_at),
    }


def as_identity(row: Row[Any]) -> ExternalIdentity:
    """Map an ``external_identities`` row to its entity.

    Args:
        row: The row.

    Returns:
        The link.
    """
    return ExternalIdentity(
        issuer=row.issuer,
        subject=row.subject,
        account_id=AccountId(row.account_id),
        provider=row.provider,
        sealed_tokens=row.sealed_tokens,
        signed_in_at=datetime.fromisoformat(row.signed_in_at),
        checked_at=datetime.fromisoformat(row.checked_at),
        next_check_at=datetime.fromisoformat(row.next_check_at),
        access_until=datetime.fromisoformat(row.access_until),
        linked_at=from_optional_stamp(row.linked_at),
    )
