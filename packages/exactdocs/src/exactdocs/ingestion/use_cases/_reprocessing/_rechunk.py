"""Re-chunk every version of a library."""

import asyncio
import logging
from dataclasses import dataclass, field
from functools import partial

from exactdocs.ingestion.constants import KNOWN_BATCH, PARSER_VERSION
from exactdocs.ingestion.errors import ReprocessFailedError, StoredTextOutdatedError
from exactdocs.ingestion.models import (
    ArticleChunk,
    CopiedArticle,
    CopiedVersion,
    ImportedArticle,
    ImportedRef,
    ImportedVersion,
    ImportSource,
    Job,
    StoredArticleTags,
)
from exactdocs.ingestion.ports.driven import (
    Checkpoints,
    Chunker,
    ChunkIndex,
    ImportedTagStore,
    JobHandler,
    JobProgress,
    LibraryLocks,
    LibrarySources,
    VersionCopier,
    VersionPublisher,
)
from exactdocs.ingestion.use_cases._activation import activate
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code
from exactdocs.ingestion.use_cases._imports._parsing._articles import cut_articles, rebuilt
from exactdocs.ingestion.use_cases._jobs._execution._no_checkpoints import NoCheckpoints
from exactdocs.ingestion.use_cases._reprocessing._one_version import OneVersion
from exactdocs.ingestion.use_cases._reprocessing._outcome import VersionOutcome
from exactdocs.ingestion.use_cases._reprocessing._reimport import reimport
from exactdocs.ingestion.use_cases._reprocessing._versions import library_versions
from exactdocs.ingestion.use_cases._shielded import discard_shielded

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class RechunkLibraryUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.RECHUNK``: nothing is fetched.

    Each version's active manifest is copied into a pending one (same articles, images and
    renames), its articles get the imported tags the tag rules give now, and they are cut with
    the library's chunking as it is now, from the stored text: a blob already chunked with that
    config takes its stored chunks. The copy is indexed and activated like an import (manual
    tags last, under the tag lock), so each version switches at once and serves its old chunks
    until then. A version whose text was stored by another parser version is re-imported at its
    commit instead (``importer``, a refresh importer without steps of its own): its text is not
    what the parser gives now, and chunks keyed with the current parser must not be cut from
    it. So is a version with an article whose stored text only a parse of its file can turn
    back into what the parser gave (``CopiedArticle.parsed``, rare). A version that fails keeps
    what it served and the others go on; the job then fails with every failure. ``done`` /
    ``total`` count versions.

    Durable steps (``checkpoints``): the list of versions, then one per version, as for
    ``ReprocessLibraryUseCase``. A version killed halfway starts over (the recovery hook
    discards its pending copy).
    """

    sources: LibrarySources
    """Where a library's settings and versions are read."""
    copier: VersionCopier
    """Copies what a version serves into a pending manifest."""
    chunker: Chunker
    """Cuts articles; configured with the library's chunking."""
    tags: ImportedTagStore
    """The imported tags of the copy."""
    versions: VersionPublisher
    """Activates or discards the copy."""
    index: ChunkIndex
    """Where the copy's chunks are stored."""
    tag_locks: LibraryLocks
    """The library's tag lock, shared with manual tagging."""
    importer: JobHandler
    """The refresh importer, for a version whose stored text is outdated."""
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
    """Makes the job's steps durable."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Re-chunk every version; raising fails the job.

        Args:
            job: The ``rechunk`` job.
            progress: Where the job reports, counting versions.

        Raises:
            ReprocessFailedError: Some versions could not be re-chunked.
        """
        step = self.checkpoints.step
        versions = await step(
            "list the versions", partial(library_versions, self.sources, job.library)
        )
        await progress.report(done=0, total=len(versions))
        total = VersionOutcome()
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            tracker = OneVersion(progress=progress, ref=current.ref, before=total)
            outcome = await step(
                f"re-chunk {current.ref}", partial(self._one, job, current, tracker)
            )
            total = total.plus(outcome)
            for problem in outcome.problems:
                await progress.problem(problem.path, problem.code, problem.reason)
            await progress.report(done=done, total=len(versions))
            await progress.chunking(chunked=total.chunked, reused=total.reused)
            await progress.parsing(parsed=total.parsed, taken=total.taken)
            if outcome.failure is not None:
                failures.append((current.ref, *outcome.failure))
        if failures:
            raise ReprocessFailedError(failures)

    async def _one(self, job: Job, current: ImportedRef, tracker: OneVersion) -> VersionOutcome:
        """Re-chunk one version from its stored text, inside its durable step.

        A version whose stored text is outdated, or only a parse can rebuild, is re-imported.

        Args:
            job: The ``rechunk`` job.
            current: The version.
            tracker: The version's progress.

        Returns:
            The version's outcome.
        """
        try:
            source = await self.sources.get(job.library)
            chunker = self.chunker.configured(source.chunking)
            copied = await self.copier.copy(
                job.library, current.ref, content_version=PARSER_VERSION
            )
        except StoredTextOutdatedError:
            return await reimport(self.importer, job, current, tracker)
        except Exception as error:
            log.warning("re-chunking %s %s failed", job.library, current.ref, exc_info=True)
            return tracker.outcome((failure_code(error), describe_failure(error)))
        if copied is None:  # removed since the versions were listed: nothing to serve
            return tracker.outcome()
        try:
            published = await self._publish(
                job.library, current.ref, copied, source, chunker, tracker
            )
        except Exception as error:
            await discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            log.warning("re-chunking %s %s failed", job.library, current.ref, exc_info=True)
            return tracker.outcome((failure_code(error), describe_failure(error)))
        except BaseException:
            await discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            raise
        if not published:
            await discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            return await reimport(self.importer, job, current, tracker)
        return tracker.outcome()

    async def _publish(
        self,
        library: str,
        ref: str,
        copied: CopiedVersion,
        source: ImportSource,
        chunker: Chunker,
        tracker: OneVersion,
    ) -> bool:
        """Re-tag and re-chunk the copy, index it, then activate it.

        ``False``, with nothing written, when an article to cut is one only its file can
        rebuild (``CopiedArticle.parsed``): the version is then re-imported instead.

        Args:
            library: The library ID.
            ref: The version's ref.
            copied: The pending copy.
            source: The library's settings.
            chunker: Cuts with the library's chunking.
            tracker: The version's progress.

        Returns:
            True once the copy is active.
        """
        blobs = list(dict.fromkeys(a.blob_sha for a in copied.articles))
        found: dict[str, tuple[ArticleChunk, ...]] = {}
        for start in range(0, len(blobs), KNOWN_BATCH):
            found |= await self.index.known(chunker.config_hash, blobs[start : start + KNOWN_BATCH])
        uncut: dict[str, CopiedArticle] = {}
        for article in copied.articles:
            if article.blob_sha not in found:
                uncut.setdefault(article.blob_sha, article)
        parsed = await asyncio.to_thread(rebuilt, uncut.values())
        if len(parsed) < len(uncut):
            return False
        unknown = {blob_sha: article for (_, blob_sha), article in parsed.items()}
        wanted = {
            a.path: StoredArticleTags(
                path=a.path, front_matter=a.front_matter, tags=a.tags
            ).retagged(source.tag_rules)
            for a in copied.articles
        }
        tagged = await self.tags.set_imported_tags(copied.manifest_id, wanted)
        cut, failed = await asyncio.to_thread(cut_articles, chunker, unknown)
        if failed:  # a re-import lists the file and serves the rest
            return False
        every = found | cut
        version = ImportedVersion(
            library=library,
            ref=ref,
            kind=copied.kind,
            commit_sha=copied.commit_sha,
            config_hash=chunker.config_hash,
            articles=tuple(
                ImportedArticle(
                    path=a.path,
                    blob_sha=a.blob_sha,
                    title=a.title,
                    tags=tagged.get(a.path, wanted[a.path].tags),
                    imported=wanted[a.path],
                    front_matter=dict(a.front_matter),
                    content=a.content,
                    chunks=every[a.blob_sha],
                )
                for a in copied.articles
            ),
            refresh=True,
        )
        await tracker.chunking(
            chunked=len(cut), reused=sum(a.blob_sha in found for a in copied.articles)
        )
        await tracker.parsing(parsed=0, taken=len(copied.articles))  # nothing parsed: all stored
        await self.index.index(copied.manifest_id, version)
        await activate(self.versions, self.index, self.tag_locks, library, copied.manifest_id)
        return True
