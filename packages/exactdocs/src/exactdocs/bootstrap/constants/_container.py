"""What the container keeps beside the domains while it runs.

Its folders in the data directory, its executor slots, and how long it waits for its
background loops when it stops.
"""

from typing import Final

WORK_DIR: Final[str] = "work"
"""Under the data dir: one folder per running git fetch."""
PROCESS_WORK_PREFIX: Final[str] = "process-"
"""On PostgreSQL each process keeps its fetch folders under `work/process-*` (``workdirs.py``)."""
CLAIM_TRIES: Final[int] = 100
"""How often a process tries to create and lock its work folder while sweeps race it."""
CLAIM_PAUSE_SECONDS: Final[float] = 0.01
"""The pause between two tries."""
PROCESS_WORK_OWNER: Final[str] = ".owner"
"""The file in a process folder its process keeps locked (``flock``) for as long as it lives."""
KNOWN_HOSTS_FILE: Final[str] = "known_hosts"
"""Under the data dir: SSH host keys, the big three pre-seeded."""
EXECUTOR_PREFIX: Final[str] = "exactdocs-"
"""On PostgreSQL each server process runs DBOS as ``exactdocs-<slot>`` (``executors.py``)."""
EXECUTOR_LOCKS: Final[int] = 0x45584443
"""First key of the two-key PostgreSQL advisory locks that hold the executor slots (the second is
the slot); two-key locks never collide with the one-key locks of ``WRITE_LOCK`` and the others."""
SLOT_KEEPALIVES: Final[dict[str, int]] = {
    "keepalives": 1,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 3,
    "tcp_user_timeout": 10_000,
}
"""libpq TCP keepalives of the connection that holds a process's executor slot: it idles for the
process's whole life, and a NAT or load balancer would otherwise drop it unnoticed. The user
timeout (ms) ends a check whose packets a vanished host never acknowledges."""
MAX_EXECUTORS: Final[int] = 1024
"""Slots tried before a process gives up: more server processes on one database than that is a
mistake, not a deployment."""
JOBS_FILE: Final[str] = (
    "jobs.sqlite"  # under the data dir: DBOS's workflows, the durable steps of jobs
)
"""Under the data dir: DBOS's workflows, the durable steps of jobs."""
USAGE_FLUSH_SECONDS: Final[float] = 10.0
"""How often a serving process writes the usage counts it added up in memory (#510), so a
request never waits for the database; a stop writes what is left. On PostgreSQL another
process's counts reach the reports within this time."""
UPKEEP_STOP_SECONDS: Final[float] = 5.0
"""How long a stopping server waits for its cancelled nightly upkeep (embedding queueing and
cache pruning) to end; then it logs a warning and cancels it again (#308). Well under the 10 s
``docker stop`` grace, so the job worker's stop and the engine's dispose still fit after it."""
UPKEEP_RECANCEL_SECONDS: Final[float] = 1.0
"""How long a stopping server waits for its upkeep after cancelling it a second time; then it
stops without it (#308)."""
