"""The ingestion domain's closed value sets: what a job does and how git reaches a repository."""

from enum import StrEnum
from typing import Final


class JobKind(StrEnum):
    """What a job does. The job statistics list the kinds in this order."""

    # A job pickled before this enum holds its kind as plain text, which equals the member.
    IMPORT = "import"
    REFRESH = "refresh"
    REPROCESS = "reprocess"
    RETAG = "retag"
    RECHUNK = "rechunk"
    COLLECT = "collect"
    EMBED = "embed"
    PUSH = "push"


class GitTransport(StrEnum):
    """How git reaches a repository: the schemes ``RepositoryUrl.parse`` accepts."""

    HTTPS = "https"
    HTTP = "http"
    SSH = "ssh"
    """Also ``user@host:path``."""
    FILE = "file"


IMPORT_JOB: Final[JobKind] = JobKind.IMPORT
"""The kind of job that imports one version of a library."""
REFRESH_JOB: Final[JobKind] = JobKind.REFRESH
"""Imports a version the catalog has; fails if it was removed meanwhile (no resurrection)."""
IMPORT_KINDS: Final[frozenset[JobKind]] = frozenset({IMPORT_JOB, REFRESH_JOB})
"""Kinds of job that import; removal waits for them and the sync state counts them."""
REPROCESS_JOB: Final[JobKind] = JobKind.REPROCESS
"""Re-imports every version of a library at its commit after its paths changed (one job)."""
RETAG_JOB: Final[JobKind] = JobKind.RETAG
"""Re-tags every version of a library from its stored articles after its tag rules changed."""
RECHUNK_JOB: Final[JobKind] = JobKind.RECHUNK
"""Re-chunks (and re-tags) every version from its stored articles after its chunking changed."""
LIBRARY_KINDS: Final[frozenset[JobKind]] = frozenset({REPROCESS_JOB, RECHUNK_JOB, RETAG_JOB})
"""Kinds of job that touch every version of the library (their ``version`` is ``None``)."""
COLLECT_JOB: Final[JobKind] = JobKind.COLLECT
"""The kind of job that frees what removed or replaced versions left on disk."""
EMBED_JOB: Final[JobKind] = JobKind.EMBED
"""Embeds one version with the instance's embedding model, a durable step per batch (RET-01)."""
PUSH_JOB: Final[JobKind] = JobKind.PUSH
"""Syncs one pushed branch, or auto-imports after one pushed tag, when a forge's webhook said so."""
EMBED_AFTER_KINDS: Final[frozenset[JobKind]] = frozenset(
    {IMPORT_JOB, REFRESH_JOB, REPROCESS_JOB, RECHUNK_JOB}
)
"""Kinds of job whose new chunks need embedding: each queues ``embed`` jobs when it succeeds."""
CHANGE_JOBS: Final[dict[str, JobKind]] = {
    "paths": REPROCESS_JOB,
    "chunking": RECHUNK_JOB,
    "tags": RETAG_JOB,
}
"""The job that applies each kind of settings change (keyed by ``SettingsChange`` value)."""
JOB_KINDS: Final[tuple[JobKind, ...]] = tuple(JobKind)
"""Every kind of job, in the order the job statistics list them (each day counts every one)."""
