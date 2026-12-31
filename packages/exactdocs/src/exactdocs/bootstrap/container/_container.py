"""Builds, starts and stops the container of a server process."""

import asyncio
import logging
from collections.abc import AsyncGenerator, Callable
from contextlib import ExitStack, asynccontextmanager, nullcontext
from dataclasses import dataclass
from typing import Self

from exactdocs.bootstrap._wire.ai_startup import warm_ai
from exactdocs.bootstrap._wire.git import wire_git
from exactdocs.bootstrap._wire.identity import build_identity, build_usage
from exactdocs.bootstrap._wire.ingestion import build_ingestion, check_shared_key, credential_vault
from exactdocs.bootstrap._wire.read_side import ReadSide
from exactdocs.bootstrap._wire.worker import build_worker, release_check
from exactdocs.bootstrap.access.sign_in import SignInStandIns, revalidating
from exactdocs.bootstrap.ai.stand_ins import RetrievalStandIns
from exactdocs.bootstrap.constants import USAGE_FLUSH_SECONDS, WORK_DIR
from exactdocs.bootstrap.container._upkeep import ContainerUpkeep
from exactdocs.bootstrap.indexes.backends import DriftWatch, IndexBackends
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.network.outbound import describe as describe_outbound
from exactdocs.bootstrap.operations.library import LibraryOperations
from exactdocs.bootstrap.serving.release_check import checking
from exactdocs.bootstrap.serving.usage_meter import flushing
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import migrate, open_database, warn_unless_session
from exactdocs.bootstrap.storage.instance_lock import using_instance
from exactdocs.bootstrap.storage.workdirs import held, sweep_abandoned_work
from exactdocs.ingestion.adapters.driven.git_cli import sweep_stale_fetches
from exactdocs.ingestion.adapters.driving.mcp import ResolveHost, resolve_addresses
from exactdocs.ingestion.ports.driven import (
    Chunker,
    GitGateway,
    GitRemote,
    RenameSource,
    RepositoryFiles,
    RepositoryTree,
)
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class Container(ContainerUpkeep):
    """Every domain module, wired. Built once per process."""

    @classmethod
    def build(
        cls,
        settings: Settings,
        *,
        remote: GitRemote | None = None,
        gateway: GitGateway | None = None,
        renames: RenameSource | None = None,
        tree: RepositoryTree | None = None,
        files: RepositoryFiles | None = None,
        chunker: Chunker | None = None,
        retrieval: RetrievalStandIns | None = None,
        vector_extension: Callable[[], str] | None = None,
        clock: Clock | None = None,
        sign_in: SignInStandIns | None = None,
        index_backends: IndexBackends | None = None,
        resolve_host: ResolveHost | None = None,
    ) -> Self:
        """Choose driven adapters and connect domains through bridges.

        Creates the data directory (``StartupError`` when it is unusable) but opens no
        connection; ``running()`` migrates the schema and releases the engine afterwards.
        An invalid AI configuration (or one this installation cannot call) is a
        ``StartupError``. A missing ``git`` is logged here and reported as
        ``git_not_installed`` by everything that needs it, so the rest still runs. Every
        argument but ``settings`` replaces a production adapter, for tests and the eval suite.

        Args:
            settings: The runtime configuration.
            remote: Lists a repository's refs instead of the system ``git``.
            gateway: Fetches repositories instead of the system ``git``; it detects no renames
                unless ``renames`` is given too.
            renames: Detects renamed articles instead of the system ``git``.
            tree: Looks at one commit's tree without a checkout (previews) instead of the system
                ``git``.
            files: Reads instruction files instead of the system ``git``.
            chunker: Replaces the Markdown chunker.
            retrieval: Replace retrieval's AI adapters: the role resolution over the configured
                AI profiles, the AI retrieval modes, pydantic-ai's model construction and
                embedding models (the eval suite: an in-process one), and the recorder of the
                agentic explorer's reads (the eval suite's trace check).
            vector_extension: Finds sqlite-vec's extension (tests: one that cannot load).
            clock: Decides retrieval's spend windows.
            sign_in: Replace the identity domain's time and the identity providers' network.
            index_backends: Replace the external backends the settings name (tests: several
                containers sharing one in-memory backend).
            resolve_host: Replaces the system resolver of the MCP import address check.

        Returns:
            The container, not running yet.
        """
        outbound_network(settings.outbound)  # an unusable proxy or CA bundle stops the start here
        engine = open_database(settings)  # creates the data dir first (or says why not)
        check_shared_key(settings, engine)
        # The system `git` stands in for every git adapter a test did not hand in.
        git = wire_git(
            settings,
            engine,
            remote=remote,
            gateway=gateway,
            renames=renames,
            tree=tree,
            files=files,
        )
        vault = credential_vault(settings, engine)
        identity = build_identity(settings, engine, sign_in or SignInStandIns())
        read = ReadSide.build(
            engine,
            settings,
            access=identity.access,
            searchers=identity.searchers,
            retrieval=retrieval,
            vector_extension=vector_extension,
            clock=clock,
            index_backends=index_backends,
        )
        ingestion = build_ingestion(
            settings,
            engine,
            catalog=read.catalog,
            retrieval=read.retrieval,
            vault=vault,
            github_app=git.github_app,
            access=identity.access,
            remote=git.remote,
            gateway=git.gateway,
            tree=git.tree,
            chunker=chunker,
            renames=git.renames,
            files=git.files,
        )
        operations = LibraryOperations.build(
            engine, catalog=read.catalog, retrieval=read.retrieval, ingestion=ingestion
        )
        return cls(
            settings=settings,
            engine=engine,
            access=identity.access,
            resolve_host=resolve_host or resolve_addresses,
            work_owner=git.work_owner,
            sign_in_client=identity.client,
            github_app=git.github_app,
            index_backends=read.index_backends,
            release_check=release_check(settings, engine),
            drift=DriftWatch(check=read.retrieval.check_external_indexes)
            if read.index_backends.search is not None or read.index_backends.vectors is not None
            else None,
            search_choice=read.search_choice,
            local=read.local,
            local_roles=read.local_roles,
            catalog=read.catalog,
            identity=identity.module,
            ingestion=ingestion,
            retrieval=read.retrieval,
            usage=build_usage(settings, engine, identity, clock),
            list_libraries=operations.list_libraries,
            list_versions=operations.list_versions,
            save_provider=operations.save_provider,
            set_library_retrieval=operations.set_library_retrieval,
            job_worker=build_worker(settings, engine, ingestion),
        )

    @asynccontextmanager
    async def running(self, *, jobs: bool = True) -> AsyncGenerator[None]:
        """Migrate the database, serve, then release the connections.

        ``jobs`` also runs the job worker (and the recovery before it). Only the HTTP server
        does: on SQLite one process runs jobs; on PostgreSQL every server process does.

        A container runs once at a time: a second run would share the engine, and whichever
        stopped first would dispose it under the other, stranding the connections the other had
        checked out (a job worker's poll). ``RuntimeError`` refuses it; the app's lifespan is
        such a run, so a container whose app is served is not run on its own as well.

        Args:
            jobs: Also run the job worker, and the recovery before it.

        Yields:
            Control while the container serves.

        Raises:
            RuntimeError: The container is already running.
        """
        if not self._run.acquire(blocking=False):
            message = "this container is already running; run it once (or through its app)"
            raise RuntimeError(message)
        instance = ExitStack()
        try:
            # Held while it runs: a move to PostgreSQL refuses meanwhile (#698).
            instance.enter_context(using_instance(self.engine))
            network = outbound_network(self.settings.outbound)
            if network.proxied or network.ca_bundle is not None:
                logger.info("Outbound connections (#538): %s", describe_outbound(network))
            await migrate(self.engine)
            await warn_unless_session(self.engine)  # a transaction-mode pooler (#279)
            if self.search_choice is not None:
                await self.search_choice.choose(create=True)
            await self.index_backends.open()  # one that does not answer stops the start
            await warm_ai(self.retrieval, self.local, self.local_roles)
            index = await self.retrieval.get_search_index_state()
            if index.needs_rebuild:
                stored = (
                    "has no recorded format"
                    if index.stored_format is None
                    else f"is in format {index.stored_format}"
                )
                logger.warning(
                    "The search index %s; this version writes format %s. It keeps answering as "
                    "it was built; `exactdocs reindex` rebuilds it while serving.",
                    stored,
                    index.current_format,
                )
            with held(self.work_owner) if self.work_owner else nullcontext():
                # The usage counts served while it runs are written in the background, and
                # once more at the end, before the engine is disposed.
                async with flushing(self.usage.flush_usage, every=USAGE_FLUSH_SECONDS):
                    if jobs:
                        # Fetch folders a crash left behind: on SQLite this process is the data
                        # dir's one job runner; on PostgreSQL only those of processes now gone.
                        sweep = sweep_abandoned_work if self.work_owner else sweep_stale_fetches
                        await asyncio.to_thread(sweep, self.settings.data_dir / WORK_DIR)
                        async with (
                            self.job_worker.running(),
                            self._embedding_queued(),
                            revalidating(
                                self.identity.revalidate_external_accounts,
                                every=self.settings.auth.revalidate_poll_seconds,
                            ),
                            self._drift_watched(),
                            checking(self.release_check),
                        ):
                            yield
                    else:
                        yield
        finally:
            try:
                self.local.close()  # queued local model calls are dropped, not waited for
                if self.sign_in_client is not None:
                    await self.sign_in_client.aclose()
                if self.github_app is not None:
                    await self.github_app.api.client.aclose()
                await self.index_backends.close()
                await self.engine.dispose()
            finally:
                instance.close()
                self._run.release()
