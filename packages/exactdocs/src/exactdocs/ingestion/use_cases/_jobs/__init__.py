"""Jobs: queueing, reading, cancelling, running and recovering them."""

from exactdocs.ingestion.use_cases._jobs._cancel import CancelJobUseCase
from exactdocs.ingestion.use_cases._jobs._enqueue import EnqueueJobUseCase
from exactdocs.ingestion.use_cases._jobs._execution import StopOnCancel
from exactdocs.ingestion.use_cases._jobs._reads import (
    GetJobStatsUseCase,
    GetJobUseCase,
    ListJobsUseCase,
    ListLatestJobsUseCase,
    ListLibrariesInSyncStatesUseCase,
    ListLibraryJobsUseCase,
)
from exactdocs.ingestion.use_cases._jobs._running import (
    RecoverJobsUseCase,
    RunJobUseCase,
    RunNextJobUseCase,
    SubmitQueuedJobsUseCase,
)

__all__ = [
    "CancelJobUseCase",
    "EnqueueJobUseCase",
    "GetJobStatsUseCase",
    "GetJobUseCase",
    "ListJobsUseCase",
    "ListLatestJobsUseCase",
    "ListLibrariesInSyncStatesUseCase",
    "ListLibraryJobsUseCase",
    "RecoverJobsUseCase",
    "RunJobUseCase",
    "RunNextJobUseCase",
    "StopOnCancel",
    "SubmitQueuedJobsUseCase",
]
