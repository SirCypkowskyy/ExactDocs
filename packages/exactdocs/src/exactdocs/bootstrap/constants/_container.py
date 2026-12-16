"""What the container keeps beside the domains while it runs.

Its files in the data directory, and how long it waits for its background loops when it
stops.
"""

from typing import Final

WORK_DIR: Final[str] = "work"
"""Under the data dir: one folder per running git fetch."""
KNOWN_HOSTS_FILE: Final[str] = "known_hosts"
"""Under the data dir: SSH host keys, the big three pre-seeded."""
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
