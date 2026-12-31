"""Errors about reaching a repository: its URL, its credentials, its host key and git itself.

Messages never hold the URL a user typed or a secret.
"""

from enum import StrEnum

from exactdocs_kernel import DomainError, ValidationError


class UrlProblem(StrEnum):
    """Why a URL is refused. Fixed texts: none of them can repeat what the user typed."""

    EMPTY = "it is empty"
    OPTION = "it starts with '-' or contains spaces or control characters"
    FORM = "use https://, http://, ssh://, file:// or user@host:path"
    MALFORMED = "the URL is malformed"
    SCHEME = "the scheme must be https, http, ssh or file"
    QUERY = "a query or fragment is not part of a git URL"
    FILE_HOST = "a file URL has no host: file:///path/to/repo"
    HOST = "the host name is invalid"
    CREDENTIALS = "credentials in the URL are not accepted (they would be stored and shown)"
    DOTS = "the path must not contain '.' or '..'"
    NO_OWNER = "the path needs an owner and a repository name"
    PAGE_URL = "the path has more than owner/repository (is it a link to a page?)"
    NO_ID = "no library ID can be derived from the path"
    GIT_OPTION = "it would be read as a git option"


class InvalidRepositoryUrlError(ValidationError):
    """The text is not a git URL ExactDocs accepts."""

    code = "invalid_repository_url"

    def __init__(self, problem: UrlProblem) -> None:
        """Say why the URL is refused, without repeating it.

        Args:
            problem: What is wrong with the URL.
        """
        super().__init__(f"not a usable git URL: {problem.value}")
        self.problem = problem


class NotAGitRepositoryError(ValidationError):
    """The address answers, but there is no git repository there (or none visible without login)."""

    code = "not_a_git_repository"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "no git repository was found at that address (a private repository can look the same)"
        )


class RepositoryUnreachableError(ValidationError):
    """The repository could not be contacted (DNS, connection, TLS, timeout...)."""

    code = "repository_unreachable"

    def __init__(self, reason: str) -> None:
        """Say why the repository could not be contacted.

        Args:
            reason: The failure, in a fixed text that never repeats the URL.
        """
        super().__init__(f"the repository is unreachable: {reason}")


class RepositoryAuthRequiredError(ValidationError):
    """The server wants credentials (a private repository, or one that is hidden without them)."""

    code = "repository_auth_required"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("the repository requires authentication")


class CredentialProblem(StrEnum):
    """Why a credential is refused. Fixed texts: none of them can repeat the secret."""

    EMPTY = "the token or key is empty"
    ONE_LINE = "a token is one line of at most 4096 printable characters"
    USERNAME = "a token's user name is letters, digits, '.', '_' and '-' (at most 100)"
    KEY = "a deploy key is an unencrypted private key in OpenSSH or PEM format"
    TOO_LONG = "the deploy key is too long"
    ONE_LINE_KEY = (
        "the deploy key has lost its line breaks: send it as its file holds it, the BEGIN and "
        "END lines and each line of the body on its own line"
    )
    ENCRYPTED_KEY = "the deploy key has a passphrase: use a key without one"
    HTTPS_ONLY = "an access token goes with an https:// URL (http:// only for localhost)"
    SSH_ONLY = "a deploy key goes with an ssh:// or user@host:path URL"
    APP_HOST = "the GitHub App reads only repositories on the GitHub host it is configured for"


class InvalidCredentialError(ValidationError):
    """The credential cannot be used with this repository."""

    code = "invalid_credential"

    def __init__(self, problem: CredentialProblem) -> None:
        """Say why the credential is refused, without repeating it.

        Args:
            problem: What is wrong with the credential.
        """
        super().__init__(f"not a usable credential: {problem.value}")


class CredentialsRequiredError(ValidationError):
    """The library's stored credentials cannot be read (the secret key changed): send them again."""

    code = "credentials_required"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the stored credentials of this library cannot be read with the current secret key: "
            "send the token or deploy key again"
        )


class HostKeyChangedError(ValidationError):
    """The SSH server's host key is not the one remembered for it: possibly a man in the middle."""

    code = "host_key_changed"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__(
            "the SSH host key of the server changed since it was first seen: refusing to "
            "connect (if it was rotated on purpose, remove the host from the known_hosts file)"
        )


class GitNotInstalledError(DomainError):
    """The system ``git`` binary is missing, and ExactDocs cannot read repositories without it."""

    code = "git_not_installed"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("git is not installed or not on PATH: ExactDocs needs the git binary")


class CheckoutUnreadableError(DomainError):
    """A folder of the fetched files could not be listed, so the version would be incomplete."""

    code = "checkout_unreadable"

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("a folder of the fetched files could not be read")


class SourceProblem(StrEnum):
    """Why ``add_docs`` refuses a source (#613). Fixed texts: none repeats what the agent sent."""

    LIBRARY_ID = "a library ID is /owner/repo"
    MALFORMED = "the URL is malformed"
    SCHEME = "only https:// URLs are imported over MCP"
    CREDENTIALS = "credentials are not accepted over MCP: add a private repository in the web UI"
    PORT = "no port other than 443 is used over MCP"
    HOST = "the host is not one imports over MCP may use (EXACTDOCS_MCP_IMPORT_HOSTS)"
    UNRESOLVED = "the host name does not resolve"
    PRIVATE = "the host name resolves to an address that is not public"


class SourceNotAllowedError(ValidationError):
    """A source an agent may not import from over MCP (#613): checked before anything is fetched."""

    code = "source_not_allowed"

    def __init__(self, problem: SourceProblem | UrlProblem) -> None:
        """Say why the source is refused, without repeating it (it may hold a credential).

        Args:
            problem: What is wrong with it.
        """
        super().__init__(str(problem))
