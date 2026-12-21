"""Constants of jobs: the DBOS queue and worker, job records and lists, import limits, auto-sync."""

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

# ---------------------------------------------------------------- job records and import limits
PERMANENT_IMPORT_FAILURES: Final[frozenset[str]] = frozenset({"no_articles", "import_too_large"})
"""Codes of an import that fails again at the same commit; anything else may pass next time. Not
``checkout_unreadable``: a folder that cannot be listed is the disk's state (full, out of file
handles, permissions), not the commit's.
"""
UNEXPECTED_BACKOFF_CAP: Final[timedelta] = timedelta(days=1)
"""The longest wait before an auto import that failed ``unexpected`` again is retried."""
UNEXPECTED_ERROR: Final[str] = "unexpected"
"""The ``error_code`` of a job that failed on something no domain error describes (a bug)."""
UNKNOWN_KIND_ERROR: Final[str] = "unknown_job_kind"
"""The ``error_code`` of a running job of a kind this release does not know, failed at startup."""
DEFAULT_MAX_ARTICLE_BYTES: Final[int] = 2 * 2**20
"""Files above this many bytes are skipped without being read."""
DEFAULT_MAX_IMPORT_BYTES: Final[int] = 256 * 2**20
"""An import whose selected articles add up to more than this many bytes fails."""
DEFAULT_IMPORT_BATCH_FILES: Final[int] = 100
"""Files an import parses and chunks per durable step: a resumed import loses at most these."""
DEFAULT_MAX_IMAGE_BYTES: Final[int] = 2 * 2**20
"""Referenced images above this many bytes are skipped without being read."""
DEFAULT_MAX_IMAGES_BYTES: Final[int] = 32 * 2**20
"""The images of one version are kept until they add up to this many bytes, then skipped."""
MAX_IMAGES: Final[int] = 1000
"""At most this many distinct images are imported per version; later ones are skipped."""
MAX_JOB_PROBLEMS: Final[int] = 1000
"""File problems one job records; more are counted, not kept."""
MAX_JOB_NOTES: Final[int] = 200
"""Article notes (front matter, markup) one job records (below ``MAX_JOB_PROBLEMS``); more are
dropped."""
MAX_TAG_PATTERN: Final[int] = 200
"""Longest tag pattern of an auto-sync, in characters."""
MAX_KEEP_LAST: Final[int] = 100
"""Most versions an auto-sync may keep."""
MIN_INTERVAL_MINUTES: Final[int] = 1
"""Shortest time between two auto-sync checks."""
MAX_INTERVAL_MINUTES: Final[int] = 7 * 24 * 60
"""Longest time between two auto-sync checks (a week)."""
DEFAULT_KEEP_LAST: Final[int] = 5
"""Versions an auto-sync keeps when its settings name no number."""
DEFAULT_INTERVAL_MINUTES: Final[int] = 60
"""Time between two auto-sync checks when the settings name none."""
MAX_CHECK_ERROR: Final[int] = 500
"""Longest error kept of an auto-sync check, in characters."""
QUEUED_PUSH_SQL: Final[str] = "state = 'queued' AND kind = 'push'"
"""The rows of the unique index that keeps one queued ``push`` job per (library, ref, kind)."""
ACTIVE_JOB_STATES: Final[frozenset[str]] = frozenset({"queued", "running"})
"""A job in one of these states (``JobState`` values) is unfinished: at most one import per
(library, ref) may be.
"""
UNFINISHED_JOBS_SQL: Final[str] = (
    "state IN (" + ", ".join(f"'{state}'" for state in sorted(ACTIVE_JOB_STATES)) + ")"
)
"""``ACTIVE_JOB_STATES`` as a literal SQL condition: the partial index of unfinished jobs and the
query that reads it say the same, which a bound parameter could not prove to SQLite's planner.

It must match ``UNFINISHED`` in the migration ``97095cfef767`` (which creates that index) byte for
byte: SQLite uses a partial index only for a query that spells its condition exactly like the
index's, so a condition that differs (another state, another order) silently stops the index
being used.
"""
JOB_SORT_FIELDS: Final[tuple[str, ...]] = ("id", "created_at", "state", "kind", "library")
"""What the jobs lists can be sorted by (columns that are never null); `-id` is the default, which
is newest first."""
DEFAULT_STATS_DAYS: Final[int] = 30
"""Days the job statistics cover when the request names no start: the last 30, today included."""
MAX_STATS_DAYS: Final[int] = 366
"""The most days one request for job statistics may cover (a leap year): the range is bounded."""
ABOVE_EVERY_JOB_ID: Final[str] = "\U0010ffff"
"""The first page's cursor in the SQL job repository: the last Unicode code point sorts after
every job ID (a UUID string), by code point in Python and SQLite and byte-wise in PostgreSQL's
``C`` collation alike, so the first page is bounded like the pages after it (#330).
"""
