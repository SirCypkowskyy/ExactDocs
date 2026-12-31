"""Ingestion use cases. Each one satisfies a driving port structurally, without inheriting it."""

from exactdocs.ingestion.use_cases._contents import (
    CollectGarbageUseCase,
    RemoveLibraryUseCase,
    RemoveVersionUseCase,
    TagArticleUseCase,
)
from exactdocs.ingestion.use_cases._embedding import (
    EmbedAfterJob,
    EmbeddingQueue,
    EmbedVersionUseCase,
    QueueEmbeddingUseCase,
)
from exactdocs.ingestion.use_cases._imports import ImportVersionUseCase, MarkupReaders, Skip
from exactdocs.ingestion.use_cases._interrupted import DiscardInterruptedImportUseCase
from exactdocs.ingestion.use_cases._jobs import (
    CancelJobUseCase,
    EnqueueJobUseCase,
    GetJobStatsUseCase,
    GetJobUseCase,
    ListJobsUseCase,
    ListLatestJobsUseCase,
    ListLibrariesInSyncStatesUseCase,
    ListLibraryJobsUseCase,
    RecoverJobsUseCase,
    RunJobUseCase,
    RunNextJobUseCase,
    StopOnCancel,
    SubmitQueuedJobsUseCase,
)
from exactdocs.ingestion.use_cases._libraries import (
    AddLibraryUseCase,
    AddVersionUseCase,
    GetLibraryAccessUseCase,
    ReimportVersionUseCase,
    ReplaceCredentialUseCase,
    SyncLibraryUseCase,
    TagLocks,
    UpdateLibrarySettingsUseCase,
)
from exactdocs.ingestion.use_cases._repositories import (
    CheckRepositoryUseCase,
    ListRepositoryRefsUseCase,
    PreviewRepositoryUseCase,
)
from exactdocs.ingestion.use_cases._reprocessing import (
    RechunkLibraryUseCase,
    ReprocessLibraryUseCase,
    RetagLibraryUseCase,
)
from exactdocs.ingestion.use_cases._scheduling import (
    AutoImports,
    DisableAutoSyncUseCase,
    GetAutoSyncUseCase,
    PushJobUseCase,
    RunScheduledChecksUseCase,
    SetAutoSyncUseCase,
    SwitchScheduleUseCase,
)
from exactdocs.ingestion.use_cases._sources import (
    ApplySourcesUseCase,
    PlanSourcesUseCase,
    SourcesReader,
)
from exactdocs.ingestion.use_cases._webhooks import (
    DisableWebhookUseCase,
    GetWebhookUseCase,
    ReceiveWebhookUseCase,
    SetWebhookUseCase,
)

__all__ = [
    "AddLibraryUseCase",
    "AddVersionUseCase",
    "ApplySourcesUseCase",
    "AutoImports",
    "CancelJobUseCase",
    "CheckRepositoryUseCase",
    "CollectGarbageUseCase",
    "DisableAutoSyncUseCase",
    "DisableWebhookUseCase",
    "DiscardInterruptedImportUseCase",
    "EmbedAfterJob",
    "EmbedVersionUseCase",
    "EmbeddingQueue",
    "EnqueueJobUseCase",
    "GetAutoSyncUseCase",
    "GetJobStatsUseCase",
    "GetJobUseCase",
    "GetLibraryAccessUseCase",
    "GetWebhookUseCase",
    "ImportVersionUseCase",
    "ListJobsUseCase",
    "ListLatestJobsUseCase",
    "ListLibrariesInSyncStatesUseCase",
    "ListLibraryJobsUseCase",
    "ListRepositoryRefsUseCase",
    "MarkupReaders",
    "PlanSourcesUseCase",
    "PreviewRepositoryUseCase",
    "PushJobUseCase",
    "QueueEmbeddingUseCase",
    "ReceiveWebhookUseCase",
    "RechunkLibraryUseCase",
    "RecoverJobsUseCase",
    "ReimportVersionUseCase",
    "RemoveLibraryUseCase",
    "RemoveVersionUseCase",
    "ReplaceCredentialUseCase",
    "ReprocessLibraryUseCase",
    "RetagLibraryUseCase",
    "RunJobUseCase",
    "RunNextJobUseCase",
    "RunScheduledChecksUseCase",
    "SetAutoSyncUseCase",
    "SetWebhookUseCase",
    "Skip",
    "SourcesReader",
    "StopOnCancel",
    "SubmitQueuedJobsUseCase",
    "SwitchScheduleUseCase",
    "SyncLibraryUseCase",
    "TagArticleUseCase",
    "TagLocks",
    "UpdateLibrarySettingsUseCase",
]
