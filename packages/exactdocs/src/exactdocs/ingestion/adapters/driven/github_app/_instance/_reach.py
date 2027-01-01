"""Where an app is installed, and the repositories it reads there."""

import asyncio
from math import ceil
from typing import Any

from exactdocs.ingestion.adapters.driven.github_app._answers import answered, listed, number
from exactdocs.ingestion.adapters.driven.github_app._reader import GitHubAppReader
from exactdocs.ingestion.constants._secrets import (
    APP_INSTALLATIONS,
    APP_INSTALLATIONS_AT_ONCE,
    APP_REPOSITORIES,
    APP_REPOSITORY_PAGES,
)
from exactdocs.ingestion.errors import GitHubUnavailableError, InvalidCredentialError
from exactdocs.ingestion.models import (
    AccessToken,
    AppInstallation,
    AppRepository,
    GitHubAppReach,
)


async def ask_reach(reader: GitHubAppReader) -> GitHubAppReach:
    """Ask GitHub where an app is installed and what it reads there; raises the app's errors.

    Args:
        reader: The app.

    Returns:
        Its installations, by account.
    """
    app = await reader.ask()
    url = f"{reader.api.api_url}/app/installations?per_page={APP_INSTALLATIONS}"
    found, page, turns = {}, 1, asyncio.Semaphore(APP_INSTALLATIONS_AT_ONCE)
    while True:
        shown = listed(await reader.api.call("GET", f"{url}&page={page}"))
        found |= {number(each, "id"): each for each in shown}
        if len(shown) < APP_INSTALLATIONS:
            break
        page += 1

    async def describe(each: dict[str, Any]) -> AppInstallation:
        """Describe an installation, once it is its turn.

        Args:
            each: GitHub's description of it.

        Returns:
            The installation and its repositories.
        """
        async with turns:
            return await _installation(reader, each)

    installations = await asyncio.gather(*map(describe, found.values()))
    return GitHubAppReach(
        base_url=reader.base_url,
        install_page=f"{app.page}/installations/new",
        installations=tuple(sorted(installations, key=lambda each: each.account.lower())),
    )


async def _installation(reader: GitHubAppReader, found: dict[str, Any]) -> AppInstallation:
    """Describe one installation; a suspended one gets no token, so its repositories stay unknown.

    Args:
        reader: The app.
        found: GitHub's description of the installation.

    Returns:
        The installation and its repositories.

    Raises:
        GitHubUnavailableError: The description lacks the account or its page on that GitHub.
    """
    account, page = found.get("account"), found.get("html_url")
    login = account.get("login") if isinstance(account, dict) else None
    if (
        not isinstance(login, str)
        or not isinstance(page, str)
        or not page.startswith(f"{reader.base_url}/")
    ):
        raise GitHubUnavailableError
    suspended = found.get("suspended_at") is not None
    total, repositories = (0, ()) if suspended else await _repositories(reader, number(found, "id"))
    return AppInstallation(
        account=login,
        page=page,
        every_repository=found.get("repository_selection") == "all",
        suspended=suspended,
        repositories=repositories,
        total=total,
    )


async def _repositories(
    reader: GitHubAppReader, installation: int
) -> tuple[int, tuple[AppRepository, ...]]:
    """List what an installation reads, with a token that opens no contents and is not kept.

    Args:
        reader: The app.
        installation: The installation's ID.

    Returns:
        How many repositories there are, and those GitHub lists first, sorted by name.

    Raises:
        GitHubUnavailableError: An answer lacks a field.
    """
    api = reader.api
    issued = answered(
        await api.call(
            "POST",
            f"{api.api_url}/app/installations/{installation}/access_tokens",
            body={"permissions": {"metadata": "read"}},
        )
    )
    try:
        token = AccessToken(token=issued["token"])
    except KeyError, TypeError, InvalidCredentialError:
        raise GitHubUnavailableError from None
    url = f"{api.api_url}/installation/repositories?per_page={APP_REPOSITORIES}"
    first = answered(await api.call("GET", url, token=token))
    total = number(first, "total_count")
    pages = min(ceil(total / APP_REPOSITORIES), APP_REPOSITORY_PAGES)
    more = await asyncio.gather(
        *(api.call("GET", f"{url}&page={page}", token=token) for page in range(2, pages + 1))
    )
    try:
        repositories = {
            # Keyed by ID: one created meanwhile moves others to the next page.
            number(each, "id"): AppRepository(
                repository_id=number(each, "id"),
                name=str(each["full_name"]),
                private=each.get("private") is not False,
            )
            for body in (first, *map(answered, more))
            for each in body["repositories"]
        }
    except KeyError, TypeError, AttributeError:
        raise GitHubUnavailableError from None
    by_name = tuple(sorted(repositories.values(), key=lambda each: each.name.lower()))
    return total, by_name
