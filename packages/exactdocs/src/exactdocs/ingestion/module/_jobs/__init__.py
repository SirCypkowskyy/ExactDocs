"""The job topic: its sub-builders, and the import and collection handlers the root registers.

The sub-builders build embedding, the queue and its runners, and reading jobs.
"""

from exactdocs.ingestion.module._jobs._assembly import Jobs
from exactdocs.ingestion.module._jobs._handlers import collect_job, import_job

__all__ = ["Jobs", "collect_job", "import_job"]
