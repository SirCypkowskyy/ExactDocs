"""``SqliteWebhookSecrets``: sealed webhook secrets."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.ingestion.adapters.driven.sqlite._rows import (
    conflict_insert,
    read_moment,
    stored_moment,
)
from exactdocs.ingestion.adapters.driven.sqlite._tables import webhooks
from exactdocs.ingestion.errors import WebhookSecretUnreadableError
from exactdocs.ingestion.models import Webhook
from exactdocs.ingestion.ports.driven import SecretBox
from exactdocs_kernel import SealedTextUnreadableError


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteWebhookSecrets:
    """Implements ``ports.driven.WebhookSecrets``: one sealed secret per library."""

    engine: AsyncEngine
    """The database the webhooks table lives in."""
    box: SecretBox
    """Seals secrets before they are stored and opens them when they are read."""

    async def save(self, webhook: Webhook) -> None:
        """Store the library's webhook, replacing the one it had.

        Args:
            webhook: The webhook and its secret.
        """
        values = {
            "sealed": self.box.seal(webhook.secret),
            "created_at": stored_moment(webhook.created_at),
        }
        statement = conflict_insert(self.engine, webhooks).values(library=webhook.library, **values)
        statement = statement.on_conflict_do_update(
            index_elements=[webhooks.c.library], set_=values
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def get(self, library: str) -> Webhook | None:
        """Return the library's webhook with its secret opened, or ``None``.

        Args:
            library: The library ID.

        Returns:
            The webhook, or ``None``.

        Raises:
            WebhookSecretUnreadableError: The secret does not open with the instance's key.
            AssertionError: The row has no ``created_at``, which the schema forbids.
        """
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(select(webhooks).where(webhooks.c.library == library))
            ).first()
        if row is None:
            return None
        try:
            secret = self.box.open(row.sealed)
        except SealedTextUnreadableError:
            raise WebhookSecretUnreadableError(library) from None
        created_at = read_moment(row.created_at)
        if created_at is None:
            message = "created_at is NOT NULL"
            raise AssertionError(message)
        return Webhook(library=library, secret=secret, created_at=created_at)

    async def created_at(self, library: str) -> datetime | None:
        """Say when the library's webhook was created; the secret is not opened.

        Args:
            library: The library ID.

        Returns:
            When, or ``None`` without one.
        """
        query = select(webhooks.c.created_at).where(webhooks.c.library == library)
        async with self.engine.connect() as connection:
            found = (await connection.execute(query)).scalar()
        return read_moment(found)

    async def delete(self, library: str) -> None:
        """Forget the library's webhook.

        Args:
            library: The library ID.
        """
        async with self.engine.begin() as connection:
            await connection.execute(delete(webhooks).where(webhooks.c.library == library))
