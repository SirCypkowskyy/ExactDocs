"""The instance's GitHub Apps: what they are, and connecting one in the web UI."""

from typing import Any

from pydantic import Field, SecretStr

from exactdocs.ingestion.constants._secrets import GITHUB_URL, MAX_APP_KEY
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.kinds import GitHubAppOrigin, LostGitHubApp


class GitHubAppOut(Dto):
    """A GitHub App the instance reads private repositories with. Nothing here is secret."""

    client_id: str
    """The app's client ID, which names it here."""
    origin: GitHubAppOrigin
    """Where the app comes from: `configuration` cannot be changed here."""
    base_url: str | None = None
    """The GitHub its repositories are on, such as `https://github.com`; null when `unreadable`."""
    name: str | None = None
    """Its name on GitHub; null for an app of the configuration, whose name is not stored."""
    page: str | None = None
    """Its page on GitHub, as `name`."""
    owner: str | None = None
    """The account it belongs to, as `name`: a private app is installed only there."""
    organization: bool | None = None
    """Whether that account is an organization, not a person; null when GitHub did not say."""
    unreadable: bool = False
    """True when the server's secret key changed since it was connected: connect it again."""
    libraries: int = 0
    """How many libraries are read with it."""


class GitHubAppsOut(Dto):
    """The instance's GitHub Apps."""

    apps: list[GitHubAppOut]
    """The one of the server's configuration first, then in the order they were connected."""


class GitHubAppInstallationPage(Dto):
    """Where on GitHub people install an app."""

    url: str
    """The page: it installs the app, or changes the repositories it may read."""
    installed: bool
    """Whether the app is installed on the library's repository now, and not paused there."""
    suspended: bool = False
    """The app is installed there, but someone paused it: `url` is where it is resumed."""


class AppRepositoryOut(Dto):
    """A repository an app is installed on."""

    name: str
    """`owner/name`."""
    url: str
    """Its address, to add it as a library with."""
    private: bool
    """Whether it needs the app (or a token) to be read; false: anyone can read it."""
    library: str | None = None
    """The library that already comes from it; null without one."""


class AppInstallationsOut(Dto):
    """An app on one account."""

    account: str
    """The account."""
    page: str
    """Where on GitHub its owner chooses the repositories, or uninstalls the app."""
    every_repository: bool
    """The app reads all of the account's, those created later too; false: only chosen ones."""
    suspended: bool
    """Someone paused the app on GitHub: it reads nothing, and its repositories are not known."""
    total: int
    """How many repositories it reads there."""
    repositories: list[AppRepositoryOut]
    """Up to 1000 of them, sorted by name."""


class AppRepositoriesOut(Dto):
    """What an app reads, as GitHub has it now."""

    install_page: str
    """Where on GitHub people install the app on an account."""
    installations: list[AppInstallationsOut]
    """The accounts it is installed on; empty: nowhere. A private app has its owner's at most."""


class AppInstallationQuery(Dto):
    """Ask which of the instance's apps a repository can be read with."""

    url: str = Field(min_length=1, max_length=2048)
    """The repository's address, without a user name or a password."""
    library: str | None = Field(default=None, min_length=1, max_length=200)
    """The library that comes from it, if there is one: GitHub is then asked about the repository
    the library is read from, also when it was renamed and `url` is another one's now."""


class AppInstallationOut(Dto):
    """Which of the instance's apps a repository can be read with, as GitHub has it now."""

    installed: bool
    """Whether `app` is installed on the repository; that it can read there, a check tells."""
    suspended: bool = False
    """`app` is installed there, but someone paused it on GitHub: it reads nothing until it is
    resumed on `page`. `installed` is false then."""
    app: str | None = None
    """The name of the app installed there, or of the one that belongs to the repository's owner;
    null: a new app is needed, in the owner's account.
    """
    page: str | None = None
    """Where `app` is installed on GitHub, or given more repositories."""
    lost: str | None = None
    """Without an `app`: the name of the owner's app that does not work any more."""
    lost_because: LostGitHubApp | None = None
    """What happened to it. Without `lost`, `unreadable`: the instance's secret key has changed, so
    none of its apps can be read and each is connected again."""
    organization: bool | None = None
    """Without an `app`: whether the repository's owner is an organization, whose app is created
    in the organization's settings; false for a person, null when GitHub does not say."""


class ConnectGitHubAppCommand(Dto):
    """An app that exists on GitHub already. The key is write-only: no response repeats it."""

    client_id: str = Field(min_length=1, max_length=100, pattern=r"^\S+$")
    """The app's client ID, from its settings page on GitHub."""
    private_key: SecretStr = Field(min_length=1, max_length=MAX_APP_KEY)
    """The text of the `.pem` file GitHub generated, BEGIN and END lines included."""
    base_url: str = Field(default=GITHUB_URL, min_length=1, max_length=2048)
    """The GitHub the app is registered on."""


class StartGitHubAppSetupCommand(Dto):
    """Begin creating an app on GitHub."""

    return_url: str = Field(min_length=1, max_length=2048)
    """The page of this instance GitHub sends the browser back to, with `code` and `state`."""
    account: str | None = Field(
        default=None, max_length=39, pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$"
    )
    """Who will own the app, an organization or a person: it is named after them. Null: the
    personal account signed in on GitHub."""
    organization: bool | None = None
    """Whether `account` is an organization; null: GitHub is asked."""
    base_url: str = Field(default=GITHUB_URL, min_length=1, max_length=2048)
    """The GitHub to create it on."""


class GitHubAppSetupOut(Dto):
    """What the browser posts to GitHub, as a form, to create the app."""

    action: str
    """Where to post it, the one-time `state` included."""
    manifest: dict[str, Any]
    """The form's `manifest` field, to be written as JSON: what the app may do."""


class FinishGitHubAppSetupCommand(Dto):
    """What GitHub sent back once the app was created."""

    code: SecretStr = Field(min_length=1, max_length=200)
    """Exchanged once for the app's key."""
    state: SecretStr = Field(min_length=1, max_length=200)
    """The `state` the creation was started with."""
