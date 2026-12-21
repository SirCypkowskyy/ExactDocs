"""The records ``IngestionModule.build`` and ``import_job`` take adapters, extras and limits in."""

from exactdocs.ingestion.module._inputs._import_extras import ImportExtras
from exactdocs.ingestion.module._inputs._import_limits import ImportLimits
from exactdocs.ingestion.module._inputs._webhook_stores import WebhookStores

__all__ = ["ImportExtras", "ImportLimits", "WebhookStores"]
