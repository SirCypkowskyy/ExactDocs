"""New job IDs."""

import uuid

from exactdocs.ingestion.models import JobId


def new_job_id() -> JobId:
    """Make a job ID.

    Returns:
        A UUIDv7: time-ordered, so IDs sort like creation time.
    """
    return JobId(str(uuid.uuid7()))
