"""What GitHub's answers about a membership mean."""

from http import HTTPStatus

from exactdocs.identity.errors import ProviderUnavailableError


def active_membership(membership: object) -> bool:
    """Distinguish a real membership decision from an unusable provider response.

    Args:
        membership: The successful organization or team membership response.

    Returns:
        Whether membership is active; pending membership does not admit access.

    Raises:
        ProviderUnavailableError: The membership state is missing or unrecognized.
    """
    state = membership.get("state") if isinstance(membership, dict) else None
    if not isinstance(state, str) or state not in {"active", "pending"}:
        raise ProviderUnavailableError
    return state == "active"


def member(status: int, membership: object) -> bool:
    """Read a team membership answer.

    Args:
        status: The HTTP status.
        membership: The JSON response.

    Returns:
        Whether the membership is active; 404 means none.

    Raises:
        ProviderUnavailableError: Any other status, or an unusable membership.
    """
    if status not in {HTTPStatus.OK, HTTPStatus.NOT_FOUND}:
        raise ProviderUnavailableError
    return status == HTTPStatus.OK and active_membership(membership)
