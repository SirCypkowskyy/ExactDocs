"""Errors about reading a repository through the instance's GitHub App."""

from exactdocs_kernel import ValidationError


class GitHubAppNotConfiguredError(ValidationError):
    """The credential kind ``github_app`` was used on an instance that has no GitHub App."""

    code = "github_app_not_configured"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "no GitHub App is configured on this instance: use an access token or a deploy key"
        )


class GitHubAppNoAccessError(ValidationError):
    """The GitHub App cannot read the repository: not installed there, removed or suspended."""

    code = "github_app_no_access"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the GitHub App has no access to this repository: install it on that repository, "
            "with the repository permission Contents: read-only"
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
