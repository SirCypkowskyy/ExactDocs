"""``SqliteWebhookDeliveries``: the deliveries already seen."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.ingestion.adapters.driven.sqlite._rows import conflict_insert, stored_moment
from exactdocs.ingestion.adapters.driven.sqlite._tables import webhook_deliveries
from exactdocs.ingestion.models import WebhookDelivery


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteWebhookDeliveries:
    """Implements ``ports.driven.WebhookDeliveries``: rows inserted ``ON CONFLICT DO NOTHING``.

    The insert is the check: of two processes recording one delivery, the database lets one
    row in, so exactly one sees it as new. Old rows are pruned in the same transaction.
    """

    engine: AsyncEngine
    """The database the deliveries table lives in."""

    async def record(self, delivery: WebhookDelivery, *, prune_before: datetime) -> bool:
        """Forget the old deliveries, then insert this one unless it is known.

        Args:
            delivery: The delivery.
            prune_before: Older deliveries are forgotten.

        Returns:
            True when the row was inserted.
        """
        statement = (
            conflict_insert(self.engine, webhook_deliveries)
            .values(
                library=delivery.library,
                provider=delivery.provider.value,
                delivery_id=delivery.delivery_id,
                received_at=stored_moment(delivery.received_at),
            )
            .on_conflict_do_nothing()
            # preserve_rowcount: an INSERT's rowcount is only kept on request (psycopg reports -1).
            .execution_options(preserve_rowcount=True)
        )
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(webhook_deliveries).where(
                    webhook_deliveries.c.received_at < stored_moment(prune_before)
                )
            )
            return (await connection.execute(statement)).rowcount == 1

    async def forget(self, delivery: WebhookDelivery) -> None:
        """Forget the delivery.

        Args:
            delivery: The delivery.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(webhook_deliveries).where(
                    webhook_deliveries.c.library == delivery.library,
                    webhook_deliveries.c.provider == delivery.provider.value,
                    webhook_deliveries.c.delivery_id == delivery.delivery_id,
                )
            )

    async def delete_for(self, library: str) -> None:
        """Forget every delivery of the library.

        Args:
            library: The library ID.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(webhook_deliveries).where(webhook_deliveries.c.library == library)
            )
