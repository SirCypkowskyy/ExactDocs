"""No job runner: queued jobs wait for RunNextJob."""

from exactdocs.ingestion.models import Job


class NoRunner:
    """The default ``runner`` of ``build``: jobs wait in the repository for ``RunNextJob``."""

    async def submit(self, job: Job) -> None:
        """Do nothing: the job waits in the repository.

        Args:
            job: The queued job.
        """
        del job
