"""Hand the jobs still queued to the runner."""

from collections.abc import Collection

from exactdocs.ingestion.ports.driven import JobRepository, JobRunner


async def submit_queued(jobs: JobRepository, runner: JobRunner, skip: Collection[str]) -> None:
    """Hand every queued job to the runner, oldest first.

    Args:
        jobs: Where jobs are stored.
        runner: What runs queued jobs.
        skip: IDs of jobs not to hand over.
    """
    for job in await jobs.list_queued():
        if job.id not in skip:
            await runner.submit(job)
