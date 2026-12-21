"""Wiring of the ingestion domain: driven adapters in, driving ports out.

It does not pick adapters itself; the composition root (``exactdocs.bootstrap``) passes them in,
together with the job kinds it supports. ``import_job`` builds the import's handler and hook.
"""

from exactdocs.ingestion.module._ingestion import IngestionModule, collect_job, import_job

__all__ = ["IngestionModule", "collect_job", "import_job"]
