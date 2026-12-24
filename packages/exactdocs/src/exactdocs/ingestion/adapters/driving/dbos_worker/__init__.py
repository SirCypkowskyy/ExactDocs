"""The job worker: DBOS runs every job as a durable workflow, started in the app's lifespan.

A workflow's completed steps are stored in DBOS's system database (its own SQLite file, or a
schema of the app's PostgreSQL database), so a job that was running when the process died (a
crash, a deploy, ``kill -9``) resumes at its first unfinished step on the next start instead of
starting over. The queue runs at most ``concurrency`` jobs at once per process and one per
library across every process (the library is the queue's partition key).

On PostgreSQL several processes share the queue. Each runs DBOS under an executor ID of its own
(``executors``), and a process adopts the pending workflows of executors no live process holds,
at start and then every ``resubmit_interval``.

A DBOS schedule (``schedule``, a cron expression with seconds) also runs ``RunScheduledChecks``
on every tick: the scheduled check of the libraries that are due (SYNC-02).
"""

from exactdocs.ingestion.adapters.driving.dbos_worker._worker import DbosJobWorker

__all__ = ["DbosJobWorker"]
