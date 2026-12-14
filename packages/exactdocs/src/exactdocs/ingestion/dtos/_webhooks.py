"""Webhooks: creating and listing them, and receiving a delivery."""

from datetime import datetime
from typing import Literal, Self

from pydantic import Field

from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.models import (
    Webhook,
)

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
    job_ids: list[str] = Field(default=[])
    """The `push` jobs queued by this delivery (empty when they joined waiting ones)."""
