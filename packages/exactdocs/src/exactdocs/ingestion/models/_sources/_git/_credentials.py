"""The credential a private repository is read with: a token, a deploy key or the GitHub App."""

import base64
import json
from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.ingestion.constants import OPENSSH_MAGIC
from exactdocs.ingestion.constants._models import _LOOPBACK, _MAX_KEY, _MAX_TOKEN, _TOKEN_USER
from exactdocs.ingestion.errors import CredentialProblem, InvalidCredentialError
from exactdocs.ingestion.kinds import CredentialKind
from exactdocs.ingestion.models._sources._git._urls import RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class AccessToken:
    """An HTTPS token (a personal or project access token); ``username`` is what the host expects.

    GitHub and GitLab accept any user name next to a token; Bitbucket repository tokens want
    ``x-token-auth``. ``repr`` never shows the token.
    """

    token: str = field(repr=False)
    """The token, on one line."""
    username: str = "x-access-token"
    """The user name sent with the token."""

    def __post_init__(self) -> None:
        """Refuse a token that is empty, not one line or too long, or a bad user name.

        Raises:
            InvalidCredentialError: The token or the user name cannot be used.
        """
        if not self.token:
            raise InvalidCredentialError(CredentialProblem.EMPTY)
        if (
            len(self.token) > _MAX_TOKEN
            or not self.token.isprintable()
            or self.token != self.token.strip()
        ):
            raise InvalidCredentialError(CredentialProblem.ONE_LINE)
        if not _TOKEN_USER.fullmatch(self.username):
            raise InvalidCredentialError(CredentialProblem.USERNAME)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeployKey:
    """An SSH private key without a passphrase, kept in the OpenSSH or PEM text format."""

    private_key: str = field(repr=False)
    """The key, armour lines included; normalized to ``\\n`` line ends and a final newline."""

    def __post_init__(self) -> None:
        """Normalize the key; refuse one that is empty, too long, flattened or encrypted.

        Raises:
            InvalidCredentialError: The key cannot be used.
        """
        key = self.private_key.replace("\r\n", "\n").strip()
        if not key:
            raise InvalidCredentialError(CredentialProblem.EMPTY)
        if len(key) > _MAX_KEY:
            raise InvalidCredentialError(CredentialProblem.TOO_LONG)
        lines = key.split("\n")
        if len(lines) == 1 and key.startswith("-----BEGIN ") and "-----END " in key:
            # A password box or a JSON client flattened it. Re-wrapping a secret here would
            # guess at its layout; saying why is safer, and the web form re-wraps it itself.
            raise InvalidCredentialError(CredentialProblem.ONE_LINE_KEY)
        if (
            not (lines[0].startswith("-----BEGIN ") and lines[0].endswith("PRIVATE KEY-----"))
            or not lines[-1].startswith("-----END ")
            or any(not line.isprintable() for line in lines)
        ):
            raise InvalidCredentialError(CredentialProblem.KEY)
        if _has_passphrase(lines):
            raise InvalidCredentialError(CredentialProblem.ENCRYPTED_KEY)
        object.__setattr__(self, "private_key", key + "\n")  # ssh wants the final newline


def _has_passphrase(lines: Sequence[str]) -> bool:
    """Whether the key is encrypted: said in a PEM armour or header, or an OpenSSH cipher.

    ssh would only prompt for it (and, with no terminal, fail as if the repository refused the
    key), so it is refused here with words that say why. An OpenSSH key names its cipher right
    after the magic: ``none`` when there is no passphrase.

    Args:
        lines: The key's lines, armour included.

    Returns:
        True when the key needs a passphrase.
    """
    if "ENCRYPTED" in lines[0] or any(line.startswith("Proc-Type: 4,ENCRYPTED") for line in lines):
        return True
    if "OPENSSH" not in lines[0]:
        return False
    try:
        blob = base64.b64decode("".join(lines[1:-1]), validate=True)
    except ValueError:
        return False
    if not blob.startswith(OPENSSH_MAGIC):
        return False
    rest = blob[len(OPENSSH_MAGIC) :]
    size = int.from_bytes(rest[:4])
    return rest[4 : 4 + size] not in {b"none", b""}


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppAccess:
    """A repository one of the instance's GitHub Apps reads: GitHub's IDs, nothing secret.

    The repository's ID, not its name, says which one: another repository created later under
    the same name is never read.
    """

    installation_id: int
    """The app's installation on the repository's owner."""
    repository_id: int
    """The repository."""
    client_id: str | None = None
    """The app that found it; None for one stored before an instance could have several."""


GitSecret = AccessToken | DeployKey
"""What git itself can be given."""

Credential = GitSecret | GitHubAppAccess
"""What a library stores; the GitHub App's is exchanged for a token before git runs."""


def kind_of(credential: Credential) -> CredentialKind:
    """Name what a repository is read with, for people.

    Args:
        credential: The library's credential.

    Returns:
        Its kind.
    """
    match credential:
        case AccessToken():
            return CredentialKind.TOKEN
        case DeployKey():
            return CredentialKind.SSH_KEY
        case GitHubAppAccess():
            return CredentialKind.GITHUB_APP


def check_credential_fits(repository: RepositoryUrl, credential: GitSecret) -> None:
    """Refuse a credential the repository's transport cannot carry safely.

    A token over plain ``http://`` would cross the network in the clear, so only localhost (a
    local mirror, the test servers) may use it. A deploy key needs an SSH URL.

    Args:
        repository: The repository.
        credential: The token or deploy key.

    Raises:
        InvalidCredentialError: A token without https (or http to localhost), or a deploy key
            without SSH.
    """
    transport = repository.transport
    if isinstance(credential, AccessToken):
        if transport == "https" or (transport == "http" and repository.hostname in _LOOPBACK):
            return
        raise InvalidCredentialError(CredentialProblem.HTTPS_ONLY)
    if transport != "ssh":
        raise InvalidCredentialError(CredentialProblem.SSH_ONLY)


def dump_credential(library: str, scope: str, credential: Credential) -> str:
    """Serialize a credential for storage (always encrypted before it is written).

    The library and the ``credential_scope`` it was given for are part of the text, so it opens
    for that library and that host only.

    Args:
        library: The library ID.
        scope: The repository's ``credential_scope``.
        credential: The token, the deploy key or the GitHub App's access.

    Returns:
        JSON text holding the secret.
    """
    body: dict[str, str | int]
    match credential:
        case AccessToken():
            body = {"kind": "token", "token": credential.token, "username": credential.username}
        case DeployKey():
            body = {"kind": "ssh_key", "private_key": credential.private_key}
        case GitHubAppAccess():
            body = {
                "kind": "github_app",
                "installation_id": credential.installation_id,
                "repository_id": credential.repository_id,
            }
            if credential.client_id is not None:
                body["client_id"] = credential.client_id
    return json.dumps({"library": library, "scope": scope, **body})


def load_credential(library: str, scope: str, text: str) -> Credential:
    """Inverse of ``dump_credential``; ``ValueError`` when it is for another library or host.

    Args:
        library: The library ID it must be for.
        scope: The ``credential_scope`` it must be for.
        text: What ``dump_credential`` returned.

    Returns:
        The credential.

    Raises:
        ValueError: It was stored for another library or scope.
    """
    body = json.loads(text)
    if body["library"] != library or body["scope"] != scope:
        raise ValueError(library)  # a copied row, or the library now lives on another host
    if body["kind"] == "token":
        return AccessToken(token=body["token"], username=body["username"])
    if body["kind"] == "github_app":
        return GitHubAppAccess(
            installation_id=body["installation_id"],
            repository_id=body["repository_id"],
            client_id=body.get("client_id"),
        )
    return DeployKey(private_key=body["private_key"])
