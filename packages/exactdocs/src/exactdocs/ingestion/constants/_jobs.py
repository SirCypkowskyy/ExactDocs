"""Constants of the DBOS job queue and worker."""

from datetime import timedelta
from typing import Final

QUEUE: Final[str] = "exactdocs-jobs"
"""Name of the DBOS queue jobs run on."""
SCHEDULE: Final[str] = "exactdocs-scheduled-checks"
"""The DBOS schedule that ticks the scheduled checks (the worker creates it)."""
WORKFLOW: Final[str] = "exactdocs.run_job"
"""Name of the DBOS workflow that runs one job."""
STEPS_VERSION: Final[str] = "jobs-13"
"""DBOS's application version: bump it when a job's steps change (names, order or results).
``jobs-2`` added the steps of ``reprocess`` and ``retag`` (#61); ``jobs-3`` gave ``ImportedRef``
its ``origin`` and ``pinned`` (#81); ``jobs-4`` starts the import with "read the chunking
settings" and added the steps of ``rechunk`` (#67); ``jobs-5`` counted the articles parsed and
taken as stored (#164); ``jobs-6`` gave ``ArticleChunk`` its heading records (#251); ``jobs-7``
added the steps of ``embed`` (#91); ``jobs-8`` added the import's "fetch the instruction files"
and ``ImportedVersion.instructions`` (#101); ``jobs-9`` gave ``ChunkingConfig`` its
``max_section_chars`` and ``ArticleChunk`` its ``part`` (#141); ``jobs-10`` gave
``ImportedArticle`` its ``imported`` tags by source (#215); ``jobs-11`` gave ``EmbeddedBatch``
its ``left`` (#431); ``jobs-12`` gave ``ReadmeSummary`` its ``logos`` (#504); ``jobs-13`` moved
the types of the step results to their own modules and took the underscore off the private ones
(#877). A workflow of another version is not resumed: its job starts over from the beginning.
"""

EMBED_ATTEMPTS: Final[int] = 4
"""Tries of one batch of an ``embed`` job whose model did not answer for now (inside its step)."""
EMBED_RETRY_SECONDS: Final[float] = 2.0
"""The first wait before a batch is tried again; it doubles each time (2, 4, then 8 seconds)."""
_WAIT_FOR_OTHER: Final[float] = 30.0
"""Seconds."""
_THREADS: Final[int] = 32
"""The most asyncio's own default pool has (min(32, CPUs + 4))"""
_FORGET_POLL: Final[float] = (
    0.05  # seconds between looks at a finished workflow's status, while it is recorded
)
"""Seconds between looks at a finished workflow's status, while it is recorded."""
_HALT_JOBS_SHARE: Final[float] = 0.5
"""Share of ``halt_timeout`` the running jobs get to end once cancelled after a lost slot; DBOS
is stopped and the refused jobs queued again in the rest."""
_FORGET_TRIES: Final[int] = 200
"""Polls to wait for a cancelled workflow to finish before it is forgotten."""
_VACUUM_ABOVE: Final[int] = 2**20
"""Bytes of free pages."""
_LIVE: Final[list[str]] = ["ENQUEUED", "PENDING", "DELAYED"]
"""DBOS workflow states of a job that may still run."""
SCHEDULE_WORKFLOW: Final[str] = "exactdocs.scheduled_checks"
"""Name of the DBOS workflow that runs the scheduled auto-sync checks."""
EVERY_MINUTE: Final[str] = "0 * * * * *"
"""Seconds first: second 0 of every minute."""
_DONE: Final[frozenset[str]] = frozenset(
    {"SUCCESS", "ERROR", "CANCELLED", "MAX_RECOVERY_ATTEMPTS_EXCEEDED"}
)
"""DBOS workflow states of a workflow that will not run again."""
LEGACY_CODES: Final[dict[str, str]] = {
    "not valid UTF-8": "undecodable",
    "not a regular file": "not_a_file",
    "file name is not valid UTF-8": "bad_file_name",
}
"""The ``ProblemCode`` of a file problem stored before problems had codes, by its reason text."""
_LOCK_NAMESPACE: Final[str] = "exactdocs:{purpose}:{library}"
"""Text a PostgreSQL library lock is hashed from (``hashtextextended``): one key per purpose and
library, so tag and settings locks of a library never wait on each other."""
_MIN_TICK_RETENTION: Final[timedelta] = timedelta(minutes=10)
"""Shortest time an ended tick workflow is kept on PostgreSQL (see ``tick_retention``)."""
