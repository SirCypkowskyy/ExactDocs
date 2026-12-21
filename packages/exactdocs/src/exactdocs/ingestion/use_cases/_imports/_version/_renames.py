"""The renames an import stores with its version, and the newer versions' maps it renews."""

import logging
from collections.abc import Awaitable, Sequence
from dataclasses import dataclass

from exactdocs.ingestion.models import (
    Credential,
    GitRename,
    ImportedArticle,
    ImportedRef,
    ImportSource,
    Job,
    RefKind,
    compose_renames,
    is_unordered,
    previous_version,
)
from exactdocs.ingestion.ports.driven import (
    ChunkIndex,
    LibraryLocks,
    LibrarySources,
    RenameSource,
    VersionPublisher,
)
from exactdocs.ingestion.use_cases._repositories._refs import full_refs
from exactdocs_kernel import DomainError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionRenames:
    """Finds a version's renames against the previous version; never a reason to fail an import."""

    sources: LibrarySources
    """Where the library's versions and their renames are read."""
    renames: RenameSource | None
    """Where renames come from; without it none are detected."""
    versions: VersionPublisher
    """Stores a newer version's renewed map."""
    index: ChunkIndex
    """Re-tags the chunks a renewed map moves tags to."""
    tag_locks: LibraryLocks
    """Shared with ``TagArticleUseCase``: see there."""

    async def detect(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        refs: Sequence[str],
        articles: Sequence[ImportedArticle],
    ) -> tuple[str | None, tuple[GitRename, ...]]:
        """Find the renames to store with the version: ``(None, ())`` whatever goes wrong.

        A numeric tag gets what changed since the previous tag, also when a moved tag is
        re-imported; any other tag gets none. A branch (or commit) builds its map up: the
        renames its earlier syncs found are chained with this sync's (``compose_renames``). Old
        paths are filtered by the library's *current* selection, which may differ from the one
        the previous version was imported with.

        Args:
            job: The import job.
            source: The library's settings.
            credential: The library's credential, if any.
            refs: Full ref names to try when a bare SHA is refused.
            articles: The version's articles.

        Returns:
            The ref the renames start from (also when nothing moved) and the renames, or
            ``(None, ())`` when no version was compared.
        """
        if self.renames is None or job.version is None or job.commit_sha is None:
            return None, ()
        imported = await self._quietly(job, self.sources.imported_versions(job.library), [])
        before = previous_version(job.version, imported)
        if before is None or (before.ref == job.version and before.kind is RefKind.TAG):
            # A tag has no map of its own past: a re-imported (moved) tag without a numeric
            # order has nothing to be compared with, as when it was first imported.
            return None, ()
        unordered = is_unordered(job.version)
        earlier = (
            await self._quietly(job, self.sources.renames_of(job.library, job.version), [])
            if unordered
            else []
        )
        found = (
            []
            if before.commit_sha == job.commit_sha
            else await self._quietly(
                job,
                self.renames.renames(
                    source.url,
                    before.commit_sha,
                    job.commit_sha,
                    refs=[*refs, *full_refs(before.kind, before.ref)],
                    credential=credential,
                ),
                None,
            )
        )
        paths = {article.path for article in articles}
        kept = [
            rename
            for rename in found or ()
            if rename.new_path in paths
            and rename.old_path != rename.new_path
            and rename.old_path.isprintable()  # not a stray byte (a surrogate) or a control
            and source.selection.selects(rename.old_path)
        ]
        result = compose_renames(earlier, kept, paths) if unordered else tuple(kept)
        if found is None and not result:
            return None, ()  # git could not compare the two commits: no link is known
        # Also when nothing moved: the link tells the catalog which version this one follows,
        # so a path can be followed across several versions (#201).
        return before.ref, result

    async def renew_newer(
        self,
        job: Job,
        kind: RefKind,
        source: ImportSource,
        credential: Credential | None,
        refs: Sequence[str],
    ) -> None:
        """Detect the renames of each newer version whose previous version this one now is.

        A version's map is found when it is imported, against the closest older version
        imported by then; an older one imported later is closer, so the newer map is found
        again against it (git rename detection only, no re-chunking), and manual tags follow
        the new map, chunks included. The version is live already: nothing here fails it, and
        a map git cannot give leaves the newer one as it was.

        Args:
            job: The import job.
            kind: What the job's ref is.
            source: The library's settings.
            credential: The library's credential, if any.
            refs: Full ref names to try when a bare SHA is refused.
        """
        if self.renames is None or job.version is None or job.commit_sha is None:
            return
        listed = await self._quietly(job, self.sources.imported_versions(job.library), [])
        this = ImportedRef(ref=job.version, kind=kind, commit_sha=job.commit_sha)
        imported = [*(v for v in listed if v.ref != job.version), this]
        newer = [
            v
            for v in imported
            if v.ref != job.version and previous_version(v.ref, imported) == this
        ]
        for version in newer:
            found = await self._quietly(
                job,
                self.renames.renames(
                    source.url,
                    job.commit_sha,
                    version.commit_sha,
                    refs=[*full_refs(version.kind, version.ref), *refs],
                    credential=credential,
                ),
                None,
            )
            if found is None:
                continue
            kept = [
                rename
                for rename in found
                if rename.old_path != rename.new_path
                and rename.old_path.isprintable()
                and source.selection.selects(rename.old_path)
            ]
            try:
                await self._replace_renames(job.library, version.ref, job.version, kept)
            except Exception:  # the newer version keeps its map; this import is done
                log.exception("could not renew the renames of %s %s", job.library, version.ref)

    async def _replace_renames(
        self, library: str, ref: str, from_ref: str, renames: Sequence[GitRename]
    ) -> None:
        """Store the map with the version ``ref`` serves; copy the tags it moves to the chunks.

        Args:
            library: The library ID.
            ref: The version whose map is replaced.
            from_ref: The version the renames start from.
            renames: The renames.
        """
        async with self.tag_locks.of(library):
            retagged = await self.versions.replace_renames(
                library, ref, from_ref=from_ref, renames=renames
            )
            for manifest_id, articles in retagged.items():
                if articles:
                    await self.index.retag(manifest_id, articles)

    @staticmethod
    async def _quietly[T](job: Job, call: Awaitable[T], fallback: T) -> T:
        """Await ``call``; a failure (never a cancellation) is logged and ``fallback`` returned.

        Args:
            job: The import job, for the log.
            call: What to await.
            fallback: What to return when it fails.

        Returns:
            What ``call`` gave, or ``fallback``.
        """
        try:
            return await call
        except DomainError as error:  # expected: unreachable, auth, too large, ...
            log.warning("no renames known for %s %s: %s", job.library, job.version, type(error))
        except Exception:  # a missing rename map must never fail an import
            log.exception("no renames known for %s %s", job.library, job.version)
        return fallback
