"""The job handlers the composition root registers besides the module's: imports and collection."""

from collections.abc import Mapping, Sequence
from dataclasses import replace

from exactdocs.ingestion.constants._models import DEFAULT_GRACE_SECONDS
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.module._absent._inline_steps import InlineSteps
from exactdocs.ingestion.module._absent._stores._no_credentials import NoCredentials
from exactdocs.ingestion.module._inputs import ImportExtras, ImportLimits
from exactdocs.ingestion.ports.driven import (
    Checkpoints,
    Chunker,
    ChunkIndex,
    Collector,
    CredentialVault,
    GitGateway,
    ImportedTagStore,
    JobHandler,
    LibraryLocks,
    LibrarySources,
    RecoveryHook,
    RenameSource,
    StoredArticleSource,
    VersionCopier,
    VersionPublisher,
)
from exactdocs.ingestion.use_cases import (
    CollectGarbageUseCase,
    DiscardInterruptedImportUseCase,
    ImportVersionUseCase,
    MarkupReaders,
    RechunkLibraryUseCase,
    ReprocessLibraryUseCase,
    RetagLibraryUseCase,
    StopOnCancel,
)


def import_job(
    *,
    gateway: GitGateway,
    chunker: Chunker,
    sources: LibrarySources,
    versions: VersionPublisher,
    index: ChunkIndex,
    vault: CredentialVault | None = None,
    limits: ImportLimits | None = None,
    renames: RenameSource | None = None,
    stored: StoredArticleSource | None = None,
    tag_locks: LibraryLocks,
    imported_tags: ImportedTagStore,
    copier: VersionCopier,
    checkpoints: Checkpoints | None = None,
    extras: ImportExtras | None = None,
    markup: MarkupReaders,
) -> tuple[Mapping[JobKind, JobHandler], Mapping[JobKind, RecoveryHook]]:
    """Return the ``handlers`` and ``recovery_hooks`` that make the module import versions.

    Pass the same ``tag_locks`` to ``IngestionModule.build`` (see ``TagArticleUseCase``).
    The handlers re-process a library after a settings edit too: ``reprocess`` re-imports every
    version; ``rechunk`` re-chunks (and re-tags) the copies ``copier`` makes of what each
    version serves; ``retag`` re-tags them from what ``imported_tags`` has stored.
    ``stored`` lets an import take the files earlier imports stored instead of parsing them.
    ``checkpoints`` makes the import's steps durable (one per ``limits.batch_files`` files parsed
    and chunked); without it an interrupted import starts over. ``extras.guidance`` says which
    libraries keep their ``AGENTS.md`` / ``CLAUDE.md`` files with each version (RET-08), read
    with ``extras.files``; without both none do. ``markup`` writes reStructuredText, AsciiDoc
    and DocBook articles as Markdown and summarizes the root README (#887). ``extras.logos``
    keeps the default version's logo (#504), read with ``extras.files``; without both none is
    looked for.

    Args:
        gateway: Fetches a commit's files.
        chunker: Cuts articles into chunks.
        sources: Where a library's articles come from.
        versions: Publishes versions into the catalog.
        index: Where chunks are stored and searched.
        vault: Where credentials are kept; None: only public repositories work.
        limits: The most bytes an article, an import and its images may take, and the files
            parsed and chunked per durable step; None: the instance defaults.
        renames: Tells which files git sees as renamed; None: no renames are followed.
        stored: What earlier imports stored; None: every file is parsed.
        tag_locks: Lets tagging and an import's activation take turns.
        imported_tags: The imported tags of what a version serves, for ``retag``.
        copier: Copies what a version serves, for ``rechunk``.
        checkpoints: Makes the import's steps durable.
        extras: Which libraries keep their instruction files, what reads them and the logo
            candidates, and what keeps the logo of a library's default version; None: neither
            instruction files nor logos are kept.
        markup: Converts other markups by file suffix and summarizes the README.

    Returns:
        The handlers and the recovery hooks, by job kind.
    """
    limits = limits or ImportLimits()
    extras = extras or ImportExtras()
    importer = ImportVersionUseCase(
        gateway=gateway,
        chunker=chunker,
        sources=sources,
        versions=versions,
        index=index,
        vault=vault or NoCredentials(),
        max_article_bytes=limits.max_article_bytes,
        max_import_bytes=limits.max_import_bytes,
        renames=renames,
        stored=stored,
        max_image_bytes=limits.max_image_bytes,
        max_images_bytes=limits.max_images_bytes,
        batch_files=limits.batch_files,
        tag_locks=tag_locks,
        guidance=extras.guidance,
        files=extras.files,
        markup=markup,
        logos=extras.logos,
    )
    # A cancelled job stops before its next step; each step leaves nothing half done.
    importer = replace(importer, checkpoints=StopOnCancel(inner=checkpoints or InlineSteps()))
    refresher = replace(importer, refresh=True)
    hook = DiscardInterruptedImportUseCase(versions=versions, index=index)
    steps = importer.checkpoints
    # One durable step per version: the re-import inside it records none of its own.
    inline = replace(refresher, checkpoints=InlineSteps())
    handlers: dict[JobKind, JobHandler] = {
        JobKind.IMPORT: importer,
        JobKind.REFRESH: refresher,
        JobKind.REPROCESS: ReprocessLibraryUseCase(
            sources=sources, importer=inline, checkpoints=steps
        ),
        JobKind.RECHUNK: RechunkLibraryUseCase(
            sources=sources,
            copier=copier,
            chunker=chunker,
            tags=imported_tags,
            versions=versions,
            index=index,
            tag_locks=tag_locks,
            importer=inline,
            checkpoints=steps,
        ),
        JobKind.RETAG: RetagLibraryUseCase(
            sources=sources, tags=imported_tags, index=index, tag_locks=tag_locks, checkpoints=steps
        ),
    }
    # A re-tag writes each version in one transaction and is safe to redo: nothing to clean up.
    hooks = {
        JobKind.IMPORT: hook,
        JobKind.REFRESH: hook,
        JobKind.REPROCESS: hook,
        JobKind.RECHUNK: hook,
    }
    return handlers, hooks


def collect_job(
    *, collectors: Sequence[Collector], grace_seconds: int = DEFAULT_GRACE_SECONDS
) -> Mapping[JobKind, JobHandler]:
    """Return the ``handlers`` entry that makes the module free unused content, in this order.

    Args:
        collectors: What frees what each domain no longer needs, run in order.
        grace_seconds: How long something stays after it became unused.

    Returns:
        The ``collect`` handler.
    """
    return {
        JobKind.COLLECT: CollectGarbageUseCase(collectors=collectors, grace_seconds=grace_seconds)
    }
