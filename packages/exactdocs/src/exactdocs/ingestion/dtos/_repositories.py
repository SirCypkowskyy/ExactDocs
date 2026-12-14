"""Repositories: access and credentials, checks, refs and the webhooks a host calls."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr

from exactdocs.ingestion.constants import (
    REFS_TRUNCATED_DESCRIPTION,
)
from exactdocs.ingestion.constants._dtos import (
    _CREDENTIAL_DESCRIPTION,
)
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.models import (
    AccessToken,
    Credential,
    DeployKey,
    RepositoryHost,
    Webhook,
)


class GetLibraryAccessQuery(Dto):
    """Ask whether a library needs a credential to be read from its repository."""

    library: str = Field(min_length=1)
    """The library ID, `/owner/repo`."""


class LibraryAccess(Dto):
    """Whether the library's repository is private: it has a stored credential (token or key)."""

    private: bool
    """True when a token or deploy key is stored for the library."""


class AccessTokenIn(Dto):
    """An HTTPS access token for a private repository. Write-only: no response repeats it."""

    kind: Literal["token"]
    """Always `token`."""
    token: SecretStr = Field(max_length=8192)
    """The token, on one line."""
    username: str | None = Field(default=None, max_length=100)
    """What the host expects next to the token; default `x-access-token` (GitHub, GitLab). Bitbucket
    repository tokens use `x-token-auth`.
    """

    def to_model(self) -> Credential:
        """Validate and convert to the domain value.

        Returns:
            The access token.
        """
        extra = {} if self.username is None else {"username": self.username}
        return AccessToken(token=self.token.get_secret_value(), **extra)


class DeployKeyIn(Dto):
    """An SSH deploy key (private part, no passphrase). Write-only: no response repeats it."""

    kind: Literal["ssh_key"]
    """Always `ssh_key`."""
    private_key: SecretStr = Field(max_length=32768)
    """The private key as its file holds it, BEGIN and END lines included."""

    def to_model(self) -> Credential:
        """Validate and convert to the domain value.

        Returns:
            The deploy key.
        """
        return DeployKey(private_key=self.private_key.get_secret_value())


CredentialIn = Annotated[AccessTokenIn | DeployKeyIn, Field(discriminator="kind")]


class CheckRepositoryCommand(Dto):
    """Ask whether a git URL works, before anything is saved."""

    url: str = Field(min_length=1, max_length=2048)
    """HTTPS, HTTP, SSH (`ssh://` or `git@host:org/repo.git`) or file URL, without credentials."""
    credential: CredentialIn | None = Field(default=None, description=_CREDENTIAL_DESCRIPTION)
    """A credential to try the URL with; its schema description is ``_CREDENTIAL_DESCRIPTION``."""


class CheckedRepository(Dto):
    """A reachable git repository and what a new library from it would look like."""

    host: RepositoryHost
    """The hosting service, for source links."""
    library_id: str
    """The proposed `/owner/repo` library ID."""
    default_branch: str | None
    """The branch `HEAD` points at; null for an empty repository."""
    host_key_fingerprint: str | None = Field(default=None)
    """For an SSH URL, the `SHA256:...` fingerprint of the server's host key (first seen now, or
    pinned): compare it with the host's published one.
    """


class ListRepositoryRefsQuery(Dto):
    """Ask a repository for its tags and branches (a private one with a credential)."""

    url: str = Field(
        min_length=1,
        max_length=2048,
        description=CheckRepositoryCommand.model_fields["url"].description,
    )
    """The repository URL; its schema description is ``CheckRepositoryCommand.url``'s."""
    credential: CredentialIn | None = Field(default=None, description=_CREDENTIAL_DESCRIPTION)
    """The credential of a private repository; it is used for this call only, never stored."""


class RefOut(Dto):
    """A tag or branch and the commit it points at."""

    name: str
    """The tag or branch name, without `refs/tags/` or `refs/heads/`."""
    commit_sha: str
    """The full SHA of the commit it points at; for an annotated tag, the tagged commit."""


class RepositoryRefs(Dto):
    """What a repository offers as a ref, for the picker: its branches and its tags, by name."""

    default_branch: str | None
    """The branch `HEAD` points at; null when the repository has none."""
    branches: list[RefOut]
    """The branches, sorted by name."""
    tags: list[RefOut]
    """The tags, sorted by name."""
    truncated: bool = Field(description=REFS_TRUNCATED_DESCRIPTION)
    """Whether a list was cut; its schema description is ``REFS_TRUNCATED_DESCRIPTION``."""


# ---------------------------------------------------------------- push webhooks (TEAM-03)


class WebhookQuery(Dto):
    """Name the library whose webhook is read, set or turned off."""

    library: str = Field(min_length=1, max_length=200)
    """The library ID, `/owner/repo`."""


class WebhookOut(Dto):
    """A library's push webhook: whether it is on and where forges send their pushes."""

    library: str
    """The library ID, `/owner/repo`."""
    enabled: bool
    """False when the library has no webhook secret: every delivery is refused."""
    url: str | None = None
    """Where a forge sends its pushes (`POST`); set by the HTTP API, null elsewhere."""
    created_at: datetime | None = None
    """When the secret was created or last rotated; null when off."""

    @classmethod
    def from_model(cls, webhook: Webhook) -> Self:
        """Describe a webhook that is on, without its secret.

        Args:
            webhook: The library's webhook.

        Returns:
            The webhook at the boundary.
        """
        return cls(library=webhook.library, enabled=True, created_at=webhook.created_at)

    @classmethod
    def disabled(cls, library: str) -> Self:
        """Describe a library without a webhook.

        Args:
            library: The library ID.

        Returns:
            The webhook, off.
        """
        return cls(library=library, enabled=False)


class WebhookCreated(WebhookOut):
    """A new or rotated webhook, with the secret: shown in this answer only, never again."""

    secret: str
    """The shared secret to paste into the forge's webhook settings (GitHub, Bitbucket: the
    secret; GitLab: the secret token). It replaces the previous one at once."""

    @classmethod
    def created(cls, webhook: Webhook) -> Self:
        """Describe the webhook with its secret.

        Args:
            webhook: The library's new webhook.

        Returns:
            The webhook and its secret.
        """
        return cls(
            library=webhook.library,
            enabled=True,
            created_at=webhook.created_at,
            secret=webhook.secret,
        )


class ReceiveWebhookCommand(Dto):
    """A delivery from a forge, as received: verified before anything in it is read."""

    library: str = Field(min_length=1, max_length=200)
    """The library ID, `/owner/repo`, from the webhook's URL."""
    headers: dict[str, str]
    """The request's headers (names in any letter case)."""
    body: bytes
    """The raw body, exactly as received (the signature covers these bytes)."""


class WebhookReceipt(Dto):
    """What ExactDocs did with a delivery; the sync itself runs later, as a job."""

    status: Literal["queued", "duplicate", "ignored"]
    """`queued`: a `push` job runs the sync (a push of the same ref already waiting counts);
    `duplicate`: this delivery was handled before; `ignored`: nothing it pushed is followed (an
    untracked branch, a tag without auto-import, a ping)."""
    job_ids: list[str] = []
    """The `push` jobs queued by this delivery (empty when they joined waiting ones)."""
