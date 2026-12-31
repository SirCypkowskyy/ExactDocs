"""Routes about the instance's GitHub Apps: listing, connecting, creating and removing them."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, status

from exactdocs.ingestion.dtos import (
    AppInstallationOut,
    AppInstallationQuery,
    AppRepositoriesOut,
    ConnectGitHubAppCommand,
    FinishGitHubAppSetupCommand,
    GetLibraryAccessQuery,
    GitHubAppInstallationPage,
    GitHubAppSetupOut,
    GitHubAppsOut,
    StartGitHubAppSetupCommand,
)
from exactdocs.ingestion.ports.driving import (
    CheckAppInstallation,
    ConnectGitHubApp,
    FinishGitHubAppSetup,
    GetLibraryInstallationPage,
    ListAppRepositories,
    ListGitHubApps,
    RemoveGitHubApp,
    StartGitHubAppSetup,
)


def build_github_app_router(
    *,
    check_app_installation: CheckAppInstallation,
    connect_github_app: ConnectGitHubApp,
    finish_github_app_setup: FinishGitHubAppSetup,
    list_app_repositories: ListAppRepositories,
    get_library_installation_page: GetLibraryInstallationPage,
    list_github_apps: ListGitHubApps,
    remove_github_app: RemoveGitHubApp,
    start_github_app_setup: StartGitHubAppSetup,
    admin_session: Callable[..., Awaitable[str]],
) -> APIRouter:
    """Build the routes a client needs to connect apps, offer them and say how to install them.

    Args:
        check_app_installation: Says which app a repository can be read with.
        connect_github_app: Stores an app that exists on GitHub.
        finish_github_app_setup: Stores the app GitHub just created.
        list_app_repositories: Lists the repositories an app reads.
        get_library_installation_page: Finds that page for a library.
        list_github_apps: Lists the instance's apps.
        remove_github_app: Forgets a stored app.
        start_github_app_setup: Begins creating an app on GitHub.
        admin_session: The FastAPI dependency that refuses (401, 403) whoever is not an instance
            admin signed in with a session, and names that admin and session.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])
    admin_only = [Depends(admin_session)]

    @router.get("/github-apps", dependencies=admin_only)
    async def apps() -> GitHubAppsOut:
        """List the GitHub Apps that read private repositories.

        For those who may choose and change them: instance admins signed in with a session. No key
        is ever returned. GitHub is not asked.

        Returns:
            The apps.
        """
        return await list_github_apps()

    @router.put("/github-apps", dependencies=admin_only)
    async def connect(command: ConnectGitHubAppCommand) -> GitHubAppsOut:
        """Connect an app that exists on GitHub, or give a connected one a new key.

        The key is tried on GitHub first, then stored encrypted; it counts at once, without a
        restart. 409 `github_app_read_only` when the server's configuration sets this app, 422
        `invalid_github_app`, `github_app_refused` or `github_unavailable`; then nothing changes.

        Args:
            command: The app's client ID, its key and its GitHub.

        Returns:
            Every app, without the keys.
        """
        return await connect_github_app(command)

    @router.delete(
        "/github-apps/{client_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=admin_only,
    )
    async def remove(client_id: str) -> None:
        """Forget an app and its key; the app itself stays on GitHub.

        The libraries read with it keep their versions, but do not sync until another app is
        installed on their repositories or they get another credential. 409 `github_app_read_only`
        as for `PUT`.

        Args:
            client_id: The app's client ID.
        """
        await remove_github_app(client_id)

    @router.post("/github-apps/setups", status_code=status.HTTP_201_CREATED)
    async def start_setup(
        command: StartGitHubAppSetupCommand, owner: Annotated[str, Depends(admin_session)]
    ) -> GitHubAppSetupOut:
        """Begin creating an app on GitHub: the browser posts the answer to `action` as a form.

        The form has one field, `manifest`, written as JSON. The app it describes only reads
        contents, receives no events and is not public: it reads the repositories of the account
        that owns it. GitHub then sends the browser to `return_url` with a `code` and a `state`;
        pass both to `POST /github-apps/setups/finish` within an hour, from the same session.

        Args:
            command: Who will own the app, and where GitHub sends the browser back to.
            owner: The admin and their session.

        Returns:
            What the browser posts, and where.
        """
        return await start_github_app_setup(command, owner)

    @router.post("/github-apps/setups/finish")
    async def finish_setup(
        command: FinishGitHubAppSetupCommand, owner: Annotated[str, Depends(admin_session)]
    ) -> GitHubAppsOut:
        """Connect the app GitHub just created.

        422 `github_app_setup_failed` when this session did not start it, it was finished already
        or an hour has passed.

        Args:
            command: What GitHub sent back.
            owner: The admin and their session.

        Returns:
            Every app, without the keys.
        """
        return await finish_github_app_setup(command, owner)

    @router.post("/github-apps/installation", dependencies=admin_only)
    async def installation(query: AppInstallationQuery) -> AppInstallationOut:
        """Say which app a repository can be read with, as GitHub has it now.

        For the add form, before the repository is checked: the app installed on it, else the one
        that belongs to its owner. The body keeps the address out of the access log. 422
        `invalid_repository_url` or `github_unavailable`.

        Args:
            query: The repository.

        Returns:
            The app, and whether it is installed there; none when a new one is needed.
        """
        return await check_app_installation(query)

    @router.get("/github-apps/{client_id}/repositories", dependencies=admin_only)
    async def repositories(client_id: str) -> AppRepositoriesOut:
        """List the repositories an app reads, and which of them are libraries already.

        GitHub is asked each time. Only GitHub changes the list: `page` is where. 422
        `github_app_not_configured` for an app the instance does not have, `github_app_gone` when
        it was deleted on GitHub, `github_app_refused` or `github_unavailable`.

        Args:
            client_id: The app's client ID.

        Returns:
            Where the app is installed, and what it reads there.
        """
        return await list_app_repositories(client_id)

    @router.get("/libraries/{owner}/{repo}/access/installation-page")
    async def library_installation_page(owner: str, repo: str) -> GitHubAppInstallationPage:
        """Find the page on GitHub where the app is installed on a library's repository.

        For anyone who may read the library and can see that the app lost it. 422
        `github_app_no_access` when none of the instance's apps can be installed there.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.

        Returns:
            The page's address, and whether the app is installed there already.
        """
        query = GetLibraryAccessQuery(library=f"/{owner}/{repo}")
        return await get_library_installation_page(query)

    return router
