"""Run the job queue in a process of its own, as one release's server on PostgreSQL does.

``python queue_child.py <STEPS_VERSION> <log> <seconds per job> [library ...]``

It migrates the database of ``EXACTDOCS_DATABASE_URL``, starts the job worker and queues one import
per named library, in that order, then prints ``ready`` and works until SIGTERM. A job only sleeps.
Each start and each end of one is a line of the log: ``start|end <job ID> <process ID>``.

Tests use ``queue_process`` to run it.
"""

import asyncio
import os
import signal
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

from exactdocs.bootstrap._wire.worker import build_worker
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import migrate, open_database
from exactdocs.ingestion import IngestionModule
from exactdocs.ingestion.adapters.driven import dbos as dbos_adapter
from exactdocs.ingestion.adapters.driven.git_cli import MissingGit
from exactdocs.ingestion.adapters.driven.memory import NoIndex, NoRemovals
from exactdocs.ingestion.adapters.driven.sqlite import SqliteJobRepository
from exactdocs.ingestion.dtos import EnqueueJobCommand
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Job
from exactdocs.ingestion.ports import JobProgress
from exactdocs_kernel import SystemClock

CHILD = Path(__file__)


@asynccontextmanager
async def queue_process(
    version: str, log: Path, seconds: float, *libraries: str
) -> AsyncGenerator[asyncio.subprocess.Process]:
    """Run this script until the block ends (then SIGTERM), unless the test killed it before.

    Yields:
        The process, once it takes jobs and has queued its own.
    """
    process = await asyncio.create_subprocess_exec(
        sys.executable, str(CHILD), version, str(log), str(seconds), *libraries,
        stdout=asyncio.subprocess.PIPE,
    )  # fmt: skip
    try:
        assert process.stdout is not None
        async with asyncio.timeout(60):
            assert await process.stdout.readline() == b"ready\n"
        yield process
    finally:
        if process.returncode is None:
            process.terminate()
        async with asyncio.timeout(30):
            await process.wait()


class _Unused:
    """The ports a queue without real imports never calls."""

    async def is_taken(self, library_id: str) -> bool:
        raise NotImplementedError(library_id)

    async def add(self, library: object) -> str:
        raise NotImplementedError(library)

    async def discard(self, library_id: str) -> None:
        raise NotImplementedError(library_id)


async def main(version: str, log: Path, seconds: float, libraries: list[str]) -> None:
    def write(event: str, job: Job) -> None:
        with log.open("a", encoding="utf-8") as out:
            out.write(f"{event} {job.id} {os.getpid()}\n")

    async def sleep(job: Job, progress: JobProgress) -> None:
        write("start", job)
        await asyncio.sleep(seconds)
        await progress.report(done=1, total=1)
        write("end", job)

    dbos_adapter.STEPS_VERSION = version
    stopped = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stopped.set)
    settings = Settings()
    engine = open_database(settings)
    try:
        await migrate(engine)
        module = IngestionModule.build(
            jobs=SqliteJobRepository(engine=engine),
            clock=SystemClock(),
            remote=MissingGit(),
            library_ids=_Unused(),
            libraries=_Unused(),
            removals=NoRemovals(),
            index=NoIndex(),
            handlers={JobKind.IMPORT: sleep},
            recovery_hooks={},
            runner=dbos_adapter.DbosJobQueue(),
        )
        worker = replace(
            build_worker(settings, engine, module),
            version=version,
            poll_interval=0.05,
            run_scheduled_checks=None,
            switch_schedule=None,
        )
        async with worker.running():
            for n, library in enumerate(libraries):
                await module.enqueue_job(
                    EnqueueJobCommand(kind="import", library=library, version=f"v{n}")
                )
            sys.stdout.write("ready\n")
            sys.stdout.flush()
            await stopped.wait()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    release, path, duration, *names = sys.argv[1:]
    asyncio.run(main(release, Path(path), float(duration), names))
