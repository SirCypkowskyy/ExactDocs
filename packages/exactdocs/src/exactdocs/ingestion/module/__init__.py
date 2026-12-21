"""Wiring of the ingestion domain: driven adapters in, driving ports out.

It does not pick adapters itself; the composition root (``exactdocs.bootstrap``) passes them in,
together with the job kinds it supports. ``import_job`` builds the import's handler and hook.
``IngestionModule.build`` hands the construction of each topic's use cases to a sub-builder.
"""

from exactdocs.ingestion.module._ingestion import IngestionModule
from exactdocs.ingestion.module._inputs import ImportExtras, ImportLimits, WebhookStores
from exactdocs.ingestion.module._jobs import collect_job, import_job

__all__ = [
    "ImportExtras",
    "ImportLimits",
    "IngestionModule",
    "WebhookStores",
    "collect_job",
    "import_job",
]
