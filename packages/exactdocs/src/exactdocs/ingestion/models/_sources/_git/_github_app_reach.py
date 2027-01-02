"""Which repositories a GitHub App reads, and which libraries are read with one."""

from dataclasses import dataclass

from exactdocs.ingestion.models._sources._git._credentials import GitHubAppAccess
from exactdocs.ingestion.models._sources._git._github_app import GitHubAppProfile, is_on_github


@dataclass(frozen=True, slots=True, kw_only=True)
class AppRepository:
    """A repository an app is installed on."""

    repository_id: int
    """GitHub's ID of it, which a rename keeps."""
    name: str
    """``owner/name``, as GitHub writes it."""
    private: bool
    """Not everyone can read it, so a library of it needs the app."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AppInstallation:
    """An app on one account."""

    account: str
    """The account."""
    page: str
    """Where the account's owner chooses the repositories, or uninstalls the app."""
    every_repository: bool
    """It reads all of the account's, those created later too; False: only chosen ones."""
    suspended: bool
    """Someone paused it on GitHub: it reads nothing."""
    repositories: tuple[AppRepository, ...] = ()
    """Those GitHub listed first, sorted by name."""
    total: int = 0
    """How many there are."""


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppReach:
    """Where an app is installed, as GitHub has it now."""

    base_url: str
    """The GitHub it is on."""
    install_page: str
    """Where people install it on an account."""
    installations: tuple[AppInstallation, ...] = ()
    """The accounts it is on; a private app has its owner's at most."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AppLibrary:
    """A library that is read with a GitHub App."""

    library: str
    """The library ID."""
    scope: str
    """The ``credential_scope`` of its repository."""
    access: GitHubAppAccess
    """What it stores of the app."""

    def is_read_with(self, app: GitHubAppProfile) -> bool:
        """Say whether an app is the one the library was read with.

        Args:
            app: One of the instance's apps.

        Returns:
            Whether it is, on the same GitHub and with a key that opens.
        """
        return app.client_id == self.access.client_id and self._is_within_reach_of(app)

    def may_be_read_with(self, app: GitHubAppProfile, owner: str | None) -> bool:
        """Say whether an app may read it, without asking GitHub.

        A public app of another account may too, which only GitHub knows: once one has read the
        library, it is the app stored for it (``AppTakeovers``), so ``is_read_with`` finds it.

        Args:
            app: One of the instance's apps.
            owner: The account that owns its repository, which its ID need not name; None: not
                known.

        Returns:
            Whether it is the app the library was read with, or one that belongs to ``owner``. An
            app may as well when either account is not known.
        """
        return self._is_within_reach_of(app) and (
            app.client_id == self.access.client_id
            or app.owner is None
            or owner is None
            or app.belongs_to(owner)
        )

    def _is_within_reach_of(self, app: GitHubAppProfile) -> bool:
        """Say whether an app works, on the GitHub the library's repository is on.

        Args:
            app: One of the instance's apps.

        Returns:
            Whether it does.
        """
        return app.readable and is_on_github(self.scope, app.base_url)
