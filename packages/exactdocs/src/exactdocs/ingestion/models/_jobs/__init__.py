"""What a job records: the problems of its files, the plan and batches of an ``embed`` job.

The job itself, the types of its fields, how its list of skipped files is capped, and which
jobs a list is about.
"""

from exactdocs.ingestion.models._jobs._embedding import EmbeddedBatch, EmbedPlan, VersionToEmbed
from exactdocs.ingestion.models._jobs._fields import JobId, JobState, Person, SyncErrorCode
from exactdocs.ingestion.models._jobs._job import Job
from exactdocs.ingestion.models._jobs._problems import FileProblem, ProblemCode
from exactdocs.ingestion.models._jobs._queries import JobDayCount, JobFilter

__all__ = [
    "EmbedPlan",
    "EmbeddedBatch",
    "FileProblem",
    "Job",
    "JobDayCount",
    "JobFilter",
    "JobId",
    "JobState",
    "Person",
    "ProblemCode",
    "SyncErrorCode",
    "VersionToEmbed",
]
