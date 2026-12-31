"""What GitHub's answers to the app mean: a value, a wait, or one of the app's errors."""

import json
import logging
from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any

import httpx2

from exactdocs.ingestion.constants._secrets import API_MAX_RETRY_SECONDS, API_RETRY_SECONDS
from exactdocs.ingestion.errors import (
    GitHubAppGoneError,
    GitHubAppNoAccessError,
    GitHubAppRefusedError,
    GitHubAppSuspendedError,
    GitHubUnavailableError,
)

logger = logging.getLogger(__name__)


def is_passing(response: httpx2.Response) -> bool:
    """Whether a refusal is about now, not about the app: a server error or a rate limit.

    Args:
        response: An answer of 400 or more.

    Returns:
        True when asking later may help. GitHub answers a rate limit with 403 as well.
    """
    status = response.status_code
    return (
        status >= HTTPStatus.INTERNAL_SERVER_ERROR
        or status == HTTPStatus.TOO_MANY_REQUESTS
        or (
            status == HTTPStatus.FORBIDDEN
            and (
                "retry-after" in response.headers
                or response.headers.get("x-ratelimit-remaining") == "0"
            )
        )
    )


def retry_wait(response: httpx2.Response) -> float | None:
    """How long to wait before asking again.

    Args:
        response: A passing refusal.

    Returns:
        The seconds; None when GitHub asks for longer than a call waits, or limits the rate
        without saying for how long.
    """
    asked = response.headers.get("retry-after", "")
    if asked.isdecimal():
        return float(asked) if float(asked) <= API_MAX_RETRY_SECONDS else None
    if response.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR:
        return API_RETRY_SECONDS
    return None


def refusal(response: httpx2.Response) -> GitHubAppNoAccessError | GitHubAppRefusedError:
    """Say what a lasting refusal means.

    Args:
        response: The refusal.

    Returns:
        The key's error for 401, else no access: not installed (404), suspended (403), or a
        repository or permission the installation does not have (422).
    """
    logger.info("GitHub App: refused with %s", response.status_code)
    if response.status_code == HTTPStatus.UNAUTHORIZED:
        return GitHubAppRefusedError()
    return GitHubAppNoAccessError()


def answered(response: httpx2.Response) -> dict[str, Any]:
    """Read the JSON object GitHub answered.

    Args:
        response: The answer.

    Returns:
        The object.

    Raises:
        GitHubUnavailableError: It is not a JSON object.
    """
    try:
        body = json.loads(response.content)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        logger.warning("GitHub App: %s did not answer a JSON object", response.url.host)
        raise GitHubUnavailableError
    return body


def listed(response: httpx2.Response) -> list[dict[str, Any]]:
    """Read the JSON array of objects GitHub answered.

    Args:
        response: The answer.

    Returns:
        The objects.

    Raises:
        GitHubUnavailableError: It is anything else.
    """
    try:
        body = json.loads(response.content)
    except ValueError:
        body = None
    if not isinstance(body, list) or not all(isinstance(each, dict) for each in body):
        logger.warning("GitHub App: %s did not answer a JSON array", response.url.host)
        raise GitHubUnavailableError
    return body


def is_organization(account: object) -> bool | None:
    """Read what kind of account GitHub describes.

    Args:
        account: GitHub's description of an account.

    Returns:
        True for an organization, False for a person; None when it does not say.
    """
    kind = account.get("type") if isinstance(account, dict) else None
    return kind == "Organization" if kind in {"Organization", "User"} else None


def owner_of(app: Mapping[str, Any]) -> str | None:
    """Read which account an app belongs to.

    Args:
        app: GitHub's description of the app.

    Returns:
        The account's name; None when GitHub did not say.
    """
    owner = app.get("owner")
    login = owner.get("login") if isinstance(owner, dict) else None
    return login if isinstance(login, str) else None


def number(body: Mapping[str, Any], name: str) -> int:
    """Read one of GitHub's numeric IDs.

    Args:
        body: The JSON object.
        name: The field.

    Returns:
        The ID.

    Raises:
        GitHubUnavailableError: It is missing or not a number.
    """
    value = body.get(name)
    if not isinstance(value, int) or isinstance(value, bool):
        raise GitHubUnavailableError
    return value


def active(installation: Mapping[str, Any]) -> int:
    """Read the ID of an installation that is not suspended.

    Args:
        installation: The installation, as GitHub describes it.

    Returns:
        Its ID.

    Raises:
        GitHubAppSuspendedError: Someone suspended it: it reads nothing until that is undone.
    """
    if installation.get("suspended_at") is not None:
        raise GitHubAppSuspendedError
    return number(installation, "id")


def worst(refusals: Sequence[Exception]) -> Exception:
    """Choose the refusal that says best what to do about a repository no app reads.

    Args:
        refusals: Why each app does not read it.

    Returns:
        One GitHub could not answer about before all others: it may read the repository. A refused
        key before a suspended or missing installation, for the same reason. A deleted app only
        when there is no other.
    """
    order = (
        GitHubUnavailableError,
        GitHubAppRefusedError,
        GitHubAppSuspendedError,
        GitHubAppNoAccessError,
        GitHubAppGoneError,
    )
    return min(refusals, key=lambda refused: order.index(type(refused)))
