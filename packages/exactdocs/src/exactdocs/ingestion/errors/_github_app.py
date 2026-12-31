"""Errors about reading a repository through the instance's GitHub App."""

from exactdocs.ingestion.kinds import GitHubAppProblem
from exactdocs_kernel import ConflictError, ValidationError


class GitHubAppNotConfiguredError(ValidationError):
    """The credential kind ``github_app`` was used on an instance that has no GitHub App."""

    code = "github_app_not_configured"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("this instance has no GitHub App: use an access token or a deploy key")


class GitHubAppNoAccessError(ValidationError):
    """The GitHub App cannot read the repository: not installed there, or not allowed to."""

    code = "github_app_no_access"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the GitHub App has no access to this repository: install it on that repository, "
            "with the repository permission Contents: read-only, or connect an app that belongs "
            "to the repository's owner"
        )


class GitHubAppSuspendedError(ValidationError):
    """The GitHub App is installed on the repository, but someone suspended it there."""

    code = "github_app_suspended"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the GitHub App is suspended on GitHub, so it reads nothing in this repository: "
            "unsuspend it there"
        )


class GitHubAppGoneError(ValidationError):
    """GitHub knows no such app (any more): it was deleted there, not only uninstalled."""

    code = "github_app_gone"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "GitHub no longer has this instance's GitHub App: it was deleted there, so an "
            "instance admin should connect another one"
        )


class GitHubAppRefusedError(ValidationError):
    """GitHub does not accept the app's own key."""

    code = "github_app_refused"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "GitHub refused the GitHub App's key: an operator should check the app's client ID, "
            "its private key and the server's clock"
        )


class GitHubUnavailableError(ValidationError):
    """GitHub gave no usable answer to the app: it is down, unreachable or limits the rate."""

    code = "github_unavailable"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "GitHub cannot be reached or limits the GitHub App's requests; try again later"
        )


class GitHubAppReadOnlyError(ConflictError):
    """The app is set by the server's configuration, which only its operator changes."""

    code = "github_app_read_only"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the GitHub App is set by this server's configuration (EXACTDOCS_GITHUB_APP__...): "
            "change it there"
        )


class GitHubAppUnreadableError(ValidationError):
    """The stored app does not open: the instance's secret key is another one now."""

    code = "github_app_unreadable"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the stored GitHub App cannot be read with the current secret key: an instance admin "
            "should connect it again"
        )


class GitHubAppSetupError(ValidationError):
    """An answer from GitHub that no creation of this session waits for, or a code it refuses."""

    code = "github_app_setup_failed"

    def __init__(self) -> None:
        """Create the error; it does not say which check failed."""
        super().__init__(
            "this creation of a GitHub App was not started in this session, was used already or "
            "took longer than an hour: start again"
        )


class InvalidGitHubAppError(ValidationError):
    """The details an admin gave cannot be those of a GitHub App."""

    code = "invalid_github_app"

    def __init__(self, problem: GitHubAppProblem) -> None:
        """Say what is wrong, without repeating what was sent.

        Args:
            problem: What is wrong.
        """
        super().__init__(problem.value)
        self.problem = problem
