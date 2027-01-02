"""The GitHub App an instance admin connects: what is stored of it, and a creation under way."""

from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

from exactdocs.ingestion.constants._models import _LOOPBACK
from exactdocs.ingestion.errors import InvalidGitHubAppError
from exactdocs.ingestion.kinds import GitHubAppProblem


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppProfile:
    """What people may know about the instance's app: nothing secret."""

    base_url: str
    """Where the repositories it may read are, without a trailing slash."""
    client_id: str
    """The app's client ID."""
    name: str | None = None
    """Its name on GitHub; None when GitHub was not asked."""
    page: str | None = None
    """Its page on GitHub; None when GitHub was not asked."""
    owner: str | None = None
    """The account it belongs to; a private app is installed only there. None as ``name``."""
    organization: bool | None = None
    """Whether that account is an organization, not a person; None as ``name``."""
    readable: bool = True
    """False for a stored app whose key the instance's secret key does not open any more."""
    configured: bool = False
    """Set by the server's configuration, so it cannot be changed here."""

    def belongs_to(self, account: str) -> bool:
        """Say whether an account owns the app.

        Args:
            account: The account's name, in any case, as GitHub compares it.

        Returns:
            Whether it does; False when GitHub named no owner.
        """
        return self.owner is not None and self.owner.lower() == account.lower()


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppRegistration:
    """An app connected in the web UI: its profile and the key it proves itself with."""

    base_url: str
    """The GitHub it is registered on (``github_address``)."""
    client_id: str
    """The app's client ID."""
    private_key: str = field(repr=False)
    """The text of its ``.pem`` file."""
    name: str
    """Its name on GitHub."""
    page: str
    """Its page on GitHub."""
    owner: str | None = None
    """The account it belongs to, when GitHub named one."""
    organization: bool | None = None
    """Whether that account is an organization, when GitHub said."""

    @property
    def profile(self) -> GitHubAppProfile:
        """The app without its key.

        Returns:
            What people may know about it.
        """
        return GitHubAppProfile(
            base_url=self.base_url,
            client_id=self.client_id,
            name=self.name,
            page=self.page,
            owner=self.owner,
            organization=self.organization,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class StoredGitHubApps:
    """The apps connected in the web UI, in the order they were connected."""

    apps: tuple[GitHubAppRegistration, ...] = ()
    """Those the instance's secret key opens."""
    unreadable: tuple[str, ...] = ()
    """The client IDs of the others."""


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppMatch:
    """Which of the instance's apps a repository can be read with, as GitHub has it now."""

    app: GitHubAppProfile | None = None
    """The one installed on it; else the one of its owner's account, to install there."""
    installed: bool = False
    """Whether ``app`` is installed on it, and reads it."""
    suspended: bool = False
    """``app`` is installed on it, and someone paused it there; ``installed`` is False then."""
    page: str | None = None
    """The page of that installation, where it is resumed; None unless ``suspended``."""
    lost: GitHubAppProfile | None = None
    """Without an ``app``: the one of its owner's account that does not work any more."""
    deleted: bool = False
    """``lost`` was deleted on GitHub; False: GitHub refuses its key."""

    @property
    def installation_page(self) -> str | None:
        """Where ``app`` is installed, given more repositories or resumed; None without one."""
        if self.app is None:
            return None
        return self.page or f"{self.app.page}/installations/new"


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppSetup:
    """An app being created on GitHub, until GitHub sends the browser back."""

    state_hash: str
    """The hash of the ``state`` GitHub repeats; the value itself is never stored."""
    owner: str = field(repr=False)
    """Who started it: the admin and their session. Nobody else can finish it."""
    base_url: str
    """The GitHub it is created on."""
    created_at: datetime
    """When it was started."""


def github_address(text: str) -> str:
    """Check the address of a GitHub: its scheme and host, no page of it.

    Args:
        text: What was typed, such as ``https://github.com/``.

    Returns:
        The address, lower-case and without a trailing slash.

    Raises:
        InvalidGitHubAppError: It is not ``https://<host>`` (``http://`` for this machine only).
    """
    try:
        parts = urlsplit(text.strip())
        host, port = parts.hostname or "", parts.port
    except ValueError as error:
        raise InvalidGitHubAppError(GitHubAppProblem.ADDRESS) from error
    safe = parts.scheme == "https" or (parts.scheme == "http" and host in _LOOPBACK)
    beside_host = (parts.path.strip("/"), parts.query, parts.fragment, parts.username)
    if not host or not safe or any(beside_host):
        raise InvalidGitHubAppError(GitHubAppProblem.ADDRESS)
    shown = f"[{host}]" if ":" in host else host
    return f"{parts.scheme}://{shown}" + (f":{port}" if port else "")


def is_on_github(scope: str, base_url: str) -> bool:
    """Say whether repositories of a scope are on a GitHub.

    Two servers may share a host name and differ in the port. An SSH address has a port of its own,
    so with one the host name alone decides.

    Args:
        scope: The ``credential_scope`` of a repository.
        base_url: Where the GitHub is, or the scope of another repository on it.

    Returns:
        Whether they are.
    """
    own, home = urlsplit(scope), urlsplit(base_url)
    if "ssh" in {own.scheme, home.scheme}:
        return own.hostname == home.hostname
    return own.netloc.lower() == home.netloc.lower()
