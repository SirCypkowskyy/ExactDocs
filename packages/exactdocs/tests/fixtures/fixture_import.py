"""Import the fixture docs repository into a container with the real importer, every version.

Shared by the ranking suite (``tests/retrieval/ranking``) and the retrieval eval suite
(``packages/exactdocs/evals``): both search the same three imported versions.
"""

from typing import Any

from exactdocs.bootstrap.bridges import (
    CatalogLibrarySources,
    CatalogVersionPublisher,
    RetrievalChunkIndex,
)
from exactdocs.bootstrap.container import Container
from exactdocs.catalog.dtos import ChunkingIn, CreateLibraryCommand
from exactdocs.catalog.models import HostKind
from exactdocs.ingestion.adapters.driven.git_cli import GitCli
from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.adapters.driven.memory import InMemoryCredentialVault

# shortcut: a base from before #916 keeps the job kinds in constants, and the revision comparison
# imports this fixture on it; drop the fallback once no open pull request forks from before #916.
try:
    from exactdocs.ingestion.kinds import JobKind
except ModuleNotFoundError as error:
    if error.name != "exactdocs.ingestion.kinds":
        raise
    from exactdocs.ingestion.constants import JobKind  # ty: ignore[missing-module-member]
from exactdocs.ingestion.models import Job, JobId, RefKind
from exactdocs.ingestion.use_cases import ImportVersionUseCase

# shortcut: a base from before #887 parses the README inside the import, with no parser to hand
# in, and the revision comparison imports this fixture on it; drop the fallback once no open pull
# request forks from before #887.
try:
    from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser
    from exactdocs.ingestion.use_cases import MarkupReaders

    READERS: dict[str, Any] = {"markup": MarkupReaders(readme=MarkdownReadmeParser())}
except ModuleNotFoundError as error:
    if error.name != "exactdocs.ingestion.adapters.driven.readme":
        raise
    READERS = {}
from exactdocs.retrieval.dtos import (
    EmbedBatchCommand,
    EmbedVersionCommand,
    FinishEmbeddingCommand,
    UnembeddedVersionsQuery,
)
from exactdocs_kernel import SystemClock
from fixture_repo import DocsRepo, git

LIBRARY = "/fixture/docs-repo"
"""The library ID the fixture repository is imported under."""
VERSIONS = {"v1.3.0": RefKind.TAG, "v1.4.0": RefKind.TAG, "next": RefKind.BRANCH}
"""The versions imported, and what kind of ref each is."""
EVERY_HEADING = ChunkingIn(split_level=6, max_chars=None)
"""The fixture's chunking: every heading starts a chunk, as the eval dataset and the tests name its
sections (``Guide > Install > Docker > Troubleshooting`` is a ``####``). A new library's default
(#381) would hold those sections inside their parent."""
MAX_BATCHES = 10_000
"""A safety net: embedding one version never takes more batches than this."""


class _Progress:
    async def report(self, *, done: int, total: int) -> None: ...

    async def problem(self, path: str, code: object, reason: str) -> None: ...

    async def chunking(self, *, chunked: int, reused: int) -> None: ...

    async def parsing(self, *, parsed: int, taken: int) -> None: ...


def commits(docs_repo: DocsRepo) -> dict[str, str]:
    """Return the commit SHA each imported version points at."""
    return {ref: git("rev-parse", f"{ref}^{{commit}}", cwd=docs_repo.path) for ref in VERSIONS}


def importer(container: Container) -> ImportVersionUseCase:
    """The real import use case, wired to ``container``'s catalog and retrieval as jobs are.

    Args:
        container: The container the versions are imported into.

    Returns:
        The use case; call it with a queued import ``Job`` and a ``JobProgress``.
    """
    return ImportVersionUseCase(
        gateway=GitCli.locate(),
        chunker=MarkdownChunker(),
        **READERS,
        sources=CatalogLibrarySources(
            get_library=container.catalog.get_library,
            list_renames=container.catalog.list_renames,
        ),
        versions=CatalogVersionPublisher(
            store_manifest=container.catalog.store_manifest,
            activate_manifest=container.catalog.activate_manifest,
            discard_pending_manifests=container.catalog.discard_pending_manifests,
            apply_readme=container.catalog.apply_readme,
            apply_manual_tags_to=container.catalog.apply_manual_tags,
            replace_renames_of=container.catalog.replace_renames,
        ),
        index=RetrievalChunkIndex(
            index_manifest=container.retrieval.index_manifest,
            get_chunk_sets=container.retrieval.get_chunk_sets,
            discard_pending_chunks=container.retrieval.discard_pending_chunks,
            remove_chunks=container.retrieval.remove_chunks,
            retag_articles=container.retrieval.retag_articles,
        ),
        vault=InMemoryCredentialVault(),
    )


async def import_fixture(
    container: Container, docs_repo: DocsRepo, *, library: str = LIBRARY, include: str = "docs/"
) -> None:
    """Create the library and import every version into ``container``, which must be running."""
    await container.catalog.create_library(
        CreateLibraryCommand(
            id=library,
            title="Docs",
            source_url=docs_repo.file_url,
            host=HostKind.GIT,
            default_branch="main",
            include_paths=[include],
            chunking=EVERY_HEADING,
        )
    )
    run = importer(container)
    shas = commits(docs_repo)
    for ref, kind in VERSIONS.items():
        job = Job.queued(
            job_id=JobId(f"import-{ref}"),
            kind=JobKind("import"),  # a NewType before #916, an enum since
            library=library,
            version=ref,
            commit_sha=shas[ref],
            ref_kind=kind,
            now=SystemClock().now(),
        )
        await run(job, _Progress())


async def embed_fixture(container: Container) -> int:
    """Embed every version the configured embedding model does not cover yet, in this task.

    As the ``embed`` jobs would (plan, batches, finish), so a container running without jobs
    can search in a hybrid mode. Nothing happens without an embedding model.

    Args:
        container: The container, running.

    Returns:
        How many versions were embedded.
    """
    retrieval = container.retrieval
    versions = (await retrieval.list_unembedded_versions(UnembeddedVersionsQuery())).versions
    for version in versions:
        planned = await retrieval.plan_embedding(
            EmbedVersionCommand(library=version.library, ref=version.ref)
        )
        if planned.space_id is None or planned.manifest_id is None:
            continue
        for _ in range(MAX_BATCHES):
            done = await retrieval.embed_batch(
                EmbedBatchCommand(
                    library=version.library,
                    ref=version.ref,
                    manifest_id=planned.manifest_id,
                    space_id=planned.space_id,
                )
            )
            if done.finished:
                break
        await retrieval.finish_embedding(FinishEmbeddingCommand(space_id=planned.space_id))
    return len(versions)
