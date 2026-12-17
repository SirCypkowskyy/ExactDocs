"""Build the import pipeline and share its library locks with ingestion."""

from collections.abc import Mapping

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.access.caller import current_person
from exactdocs.bootstrap.bridges import IdentityAccessPolicy
from exactdocs.bootstrap.connections import CatalogAndRetrievalForIngestion
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.secrets.constants import CREDENTIALS_KEY_PURPOSE, WEBHOOK_SECRETS_PURPOSE
from exactdocs.bootstrap.secrets.instance import secret_box
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import is_postgres
from exactdocs.bootstrap.telemetry.setup import traced_job, traced_jobs
from exactdocs.catalog import CatalogModule
from exactdocs.ingestion import IngestionModule, TagLocks, collect_job, import_job
from exactdocs.ingestion.adapters.driven.asciidoc import AsciiDocConverter
from exactdocs.ingestion.adapters.driven.dbos import (
    DbosCheckpoints,
    DbosJobQueue,
    DbosScheduleSwitch,
)
from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.adapters.driven.postgres import PostgresLibraryLocks
from exactdocs.ingestion.adapters.driven.restructuredtext import RestructuredTextConverter
from exactdocs.ingestion.adapters.driven.sqlite import (
    SqliteAutoSyncStore,
    SqliteCredentialVault,
    SqliteJobRepository,
    SqliteWebhookDeliveries,
    SqliteWebhookSecrets,
)
from exactdocs.ingestion.constants import SCHEDULE
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.ports.driven import (
    Chunker,
    GitGateway,
    GitRemote,
    JobHandler,
    LibraryLocks,
    RecoveryHook,
    RenameSource,
    RepositoryFiles,
    RepositoryTree,
)
from exactdocs.retrieval import RetrievalModule
from exactdocs_kernel import SystemClock


def _library_locks(engine: AsyncEngine, purpose: str) -> LibraryLocks:
    """Return per-library locks for one purpose (``tags``, ``settings``).

    On PostgreSQL they are advisory locks every process shares; on SQLite one process runs jobs
    and serves the API, so ``asyncio`` locks are enough.

    Args:
        engine: The app's database.
        purpose: What the locks order; each purpose has its own.

    Returns:
        The locks.
    """
    if is_postgres(engine):
        return PostgresLibraryLocks(engine=engine, purpose=purpose)
    return TagLocks()


def _imports(
    settings: Settings,
    providers: CatalogAndRetrievalForIngestion,
    vault: SqliteCredentialVault,
    tag_locks: LibraryLocks,
    gateway: GitGateway,
    chunker: Chunker | None,
    renames: RenameSource | None,
    files: RepositoryFiles | None,
) -> tuple[Mapping[JobKind, JobHandler], Mapping[JobKind, RecoveryHook]]:
    """Wire the import handlers and recovery hooks.

    Args:
        settings: Import limits and batch size.
        providers: Catalog and retrieval bridges.
        vault: Repository credentials.
        tag_locks: Locks shared with manual tagging.
        gateway: Fetches repositories.
        chunker: Optional replacement for the Markdown chunker.
        renames: Detects moved files.
        files: Reads instruction files.

    Returns:
        The handlers and their recovery hooks.
    """
    return import_job(
        gateway=gateway,
        chunker=chunker or MarkdownChunker(),
        sources=providers.catalog.sources,
        versions=providers.catalog.versions,
        index=providers.retrieval.index,
        vault=vault,
        max_article_bytes=settings.max_article_bytes,
        max_import_bytes=settings.max_import_bytes,
        renames=renames,
        stored=providers.catalog.stored,
        max_image_bytes=settings.max_image_bytes,
        max_images_bytes=settings.max_images_bytes,
        checkpoints=DbosCheckpoints(),
        batch_files=settings.import_batch_files,
        converters=(RestructuredTextConverter(), AsciiDocConverter()),
        tag_locks=tag_locks,
        imported_tags=providers.catalog.imported_tags,
        copier=providers.catalog.copier,
        guidance=providers.retrieval.guidance,
        files=files,
        logos=providers.catalog.logos,
    )


def build_ingestion(
    settings: Settings,
    engine: AsyncEngine,
    *,
    catalog: CatalogModule,
    retrieval: RetrievalModule,
    vault: SqliteCredentialVault,
    access: IdentityAccessPolicy,
    remote: GitRemote,
    gateway: GitGateway,
    tree: RepositoryTree,
    chunker: Chunker | None,
    renames: RenameSource | None,
    files: RepositoryFiles | None,
) -> IngestionModule:
    """Connect ingestion to the database, git and the import queue.

    Args:
        settings: Runtime configuration.
        engine: The server database.
        catalog: Supplies library metadata and manifests.
        retrieval: Indexes imported chunks.
        vault: Repository credentials.
        access: The server's library policy.
        remote: Lists refs.
        gateway: Fetches repositories.
        tree: Reads repository trees.
        chunker: Optional replacement for the Markdown chunker.
        renames: Detects moved files.
        files: Reads instruction files.

    Returns:
        The wired ingestion module.
    """
    providers = CatalogAndRetrievalForIngestion.of(catalog=catalog, retrieval=retrieval)
    tag_locks = _library_locks(engine, "tags")
    handlers, recovery_hooks = _imports(
        settings, providers, vault, tag_locks, gateway, chunker, renames, files
    )
    return IngestionModule.build(
        jobs=SqliteJobRepository(engine=engine),
        clock=SystemClock(),
        remote=remote,
        tree=tree,
        library_ids=providers.catalog.library_ids,
        creation_library_ids=providers.catalog.creation_library_ids,
        libraries=providers.catalog.libraries,
        sources=providers.catalog.sources,
        removals=providers.removals,
        index=providers.retrieval.index,
        vault=vault,
        # The catalog first: retrieval keeps every manifest the catalog still knows.
        handlers=traced_jobs(
            settings,
            {
                **handlers,
                **collect_job(
                    collectors=[providers.catalog.collector, providers.retrieval.collector]
                ),
            },
        ),
        recovery_hooks=recovery_hooks,
        manual_tags=providers.catalog.manual_tags,
        tag_locks=tag_locks,
        settings_locks=_library_locks(engine, "settings"),
        settings=providers.catalog.settings,
        texts=providers.catalog.texts,
        runner=DbosJobQueue(),
        auto_syncs=SqliteAutoSyncStore(engine=engine),
        schedule_switch=DbosScheduleSwitch(SCHEDULE),
        embedder=providers.retrieval.embedder,
        checkpoints=DbosCheckpoints(),
        known_libraries=providers.catalog.known_libraries,
        webhooks=SqliteWebhookSecrets(
            engine=engine, box=secret_box(settings, WEBHOOK_SECRETS_PURPOSE)
        ),
        webhook_deliveries=SqliteWebhookDeliveries(engine=engine),
        wrap_handler=traced_job(settings),  # the `push` handler, built inside the module
        access=access,
        requester=current_person,
    )


def credential_vault(settings: Settings, engine: AsyncEngine) -> SqliteCredentialVault:
    """Open repository credentials before the server sets up identity.

    Args:
        settings: Instance secrets.
        engine: The server database.

    Returns:
        The vault shared by imports and repository management.
    """
    return SqliteCredentialVault(engine=engine, box=secret_box(settings, CREDENTIALS_KEY_PURPOSE))


def check_shared_key(settings: Settings, engine: AsyncEngine) -> None:
    """Refuse PostgreSQL without ``EXACTDOCS_SECRET_KEY``.

    Each process would otherwise generate its own ``secret.key``, and credentials one sealed
    could not be opened by the others.

    Args:
        settings: The instance's settings.
        engine: The app's database.

    Raises:
        StartupError: On PostgreSQL without a configured key.
    """
    if is_postgres(engine) and settings.secret_key is None:
        message = (
            "On PostgreSQL every ExactDocs process must seal private repositories' "
            "credentials with the same key: set EXACTDOCS_SECRET_KEY (at least 32 random "
            "characters, e.g. `openssl rand -base64 32`) for all of them."
        )
        raise StartupError(message)
