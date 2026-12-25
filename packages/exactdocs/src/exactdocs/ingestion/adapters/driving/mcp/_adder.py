"""``Adder``: what ``add_docs`` does with a source."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from exactdocs.ingestion.adapters.driving.mcp._answers import (
    cut_ref,
    indexed_line,
    queued_line,
    synced_line,
)
from exactdocs.ingestion.adapters.driving.mcp._checks import (
    ResolveHost,
    check_addresses,
    parse_source,
)
from exactdocs.ingestion.adapters.driving.mcp._known_library import KnownLibrary
from exactdocs.ingestion.adapters.driving.mcp._spelling import repository_key, respelling
from exactdocs.ingestion.constants._jobs import ACTIVE_JOB_STATES
from exactdocs.ingestion.constants._mcp import MAX_ANSWER_PATHS, MAX_STATUS_JOBS
from exactdocs.ingestion.dtos import (
    AddLibraryCommand,
    AddVersionCommand,
    ListLibraryJobsQuery,
    SyncLibraryCommand,
    TagRuleIn,
    UpdateLibrarySettingsCommand,
)
from exactdocs.ingestion.errors import (
    LibraryExistsError,
    LibraryIdTakenError,
    UnknownLibraryError,
    UnknownRefError,
    VersionExistsError,
    VersionImportingError,
)
from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import PathSelection
from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    ListLibraryJobs,
    SyncLibrary,
    UpdateLibrarySettings,
)
from exactdocs_kernel import ValidationError, respelled


@dataclass(frozen=True, slots=True, kw_only=True)
class Adder:
    """``add_docs``: picks ``add_library``, ``add_version`` or ``sync_library`` for a source."""

    add_library: AddLibrary
    """Creates a library and queues its import."""
    add_version: AddVersion
    """Queues the import of another version."""
    sync_library: SyncLibrary
    """Re-syncs a library's branches."""
    update_library_settings: UpdateLibrarySettings
    """Replaces the paths of a library with no imported version."""
    list_library_jobs: ListLibraryJobs
    """Lists a library's jobs."""
    find_library: Callable[[str], Awaitable[KnownLibrary | None]]
    """The library of an ID, if the caller may read one."""
    resolve_library_name: Callable[[str], Awaitable[str]]
    """The ID of the one library a name means."""
    hosts: frozenset[str]
    """The hosts imports may use."""
    resolve_host: ResolveHost
    """Resolves a host name."""

    async def __call__(self, text: str, ref: str | None, paths: list[str] | None) -> list[str]:
        """Add what the source names, as the module docstring says.

        Args:
            text: The source.
            ref: The version, if any.
            paths: Include globs for a new library, or one with no imported version, if any.

        Returns:
            One line per version.

        Raises:
            UnknownLibraryError: The source names no library the caller may read.
            LibraryExistsError: The URL's library ID is another repository's, or a library's the
                caller cannot read.
            ValidationError: Paths were given for a library with an imported version.
        """
        source = parse_source(text, hosts=self.hosts)
        library = source.library or await self.resolve_library_name(source.name or "")
        known = await self.find_library(library)
        if source.url is not None:
            await check_addresses(urlsplit(source.url).hostname or "", self.resolve_host)
            if known is None:
                try:
                    return await self._create(source.url, library, ref, paths or [])
                except LibraryIdTakenError:
                    # Created a moment ago (a repeated call), or a library hidden from the caller.
                    known = await self.find_library(library)
                    if known is None:
                        raise LibraryExistsError(library) from None
            if repository_key(known.source_url) != repository_key(source.url):
                raise LibraryExistsError(known.id)
        elif known is None:
            raise UnknownLibraryError(library)
        if paths:
            if known.versions:
                message = (
                    "paths apply to a new library, or to one with no imported version: change "
                    "them in the web UI"
                )
                raise ValidationError(message)
            return await self._replace_paths(known, ref, paths)
        if ref is None:
            return await self._sync(known)
        return await self._add_version(known, ref)

    async def _create(self, url: str, library: str, ref: str | None, paths: list[str]) -> list[str]:
        """Create the library and queue its import.

        Args:
            url: The repository.
            library: The proposed library ID.
            ref: The version, or the default branch.
            paths: Include globs; none takes those of ``context7.json``.

        Returns:
            The queued import.

        """
        added = await respelling(
            ref,
            lambda r: self.add_library(
                AddLibraryCommand(url=url, library_id=library, ref=r, include_paths=paths)
            ),
        )
        return [queued_line(added.library_id, added.ref, added.commit_sha, added.job_id)]

    async def _replace_paths(
        self, known: KnownLibrary, ref: str | None, paths: list[str]
    ) -> list[str]:
        """Retry an empty library with new paths, keeping exclusions and tag rules.

        Pin an explicit ref first. Otherwise save paths once and retry failed refs newest first.

        Args:
            known: The library; it has no imported version.
            ref: Pin this version before saving paths, or retry each failed import.
            paths: The new include paths.

        Returns:
            The paths as stored, then one line per version.
        """
        if ref is not None:
            return await self._add_version(known, ref, paths)
        updated = await self.update_library_settings(
            UpdateLibrarySettingsCommand(
                library=known.id,
                include_paths=paths,
                exclude_paths=list(known.exclude_paths),
                tag_rules=[TagRuleIn(pattern=p, tag=tag) for p, tag in known.tag_rules],
            )
        )
        lines = [f"paths of {known.id}: {', '.join(updated.include_paths)}"[:MAX_ANSWER_PATHS]]
        refs = await self._failed_refs(known.id)
        if not refs:
            return [*lines, *await self._busy(known.id, None)]
        for each in refs:
            try:
                lines.extend(await self._add_version(known, each))
            except UnknownRefError:
                # a failed ref the repository no longer has must not stop the others
                lines.append(f"not queued: {known.id}@{cut_ref(each)}, {UnknownRefError.code}")
        return lines

    async def _failed_refs(self, library: str) -> list[str]:
        """The refs of the library's failed imports, newest first, each once.

        Args:
            library: The library ID.

        Returns:
            The refs.
        """
        failed = ListLibraryJobsQuery(
            library=library, state=[JobState.FAILED], kind=[JobKind.IMPORT], limit=MAX_STATUS_JOBS
        )
        page = await self.list_library_jobs(failed)
        return list(dict.fromkeys(job.version for job in page.jobs if job.version))

    async def _add_version(
        self, known: KnownLibrary, ref: str, paths: list[str] | None = None
    ) -> list[str]:
        """Queue a version unless it is indexed or importing already.

        Args:
            known: The library.
            ref: The version.
            paths: Replacement includes for a retry before the first import.

        Returns:
            The queued import, the indexed version, or the import in progress.
        """
        indexed = ref if ref in known.versions else respelled(ref, known.versions)
        if indexed is not None:
            return [indexed_line(known, indexed)]
        try:
            added = await respelling(
                ref,
                lambda r: self.add_version(
                    AddVersionCommand(library=known.id, ref=r or ref, include_paths=paths)
                ),
            )
        except VersionExistsError as exc:
            return [indexed_line(known, exc.ref)]
        except VersionImportingError as exc:
            busy = await self._busy(known.id, exc.ref)
            return busy if paths is None else [*busy, f"paths unchanged: {known.id}"]
        queued = queued_line(added.library_id, added.ref, added.commit_sha, added.job_id)
        if paths is None:
            return [queued]
        saved = ", ".join(PathSelection.of(paths).include)
        return [f"paths of {known.id}: {saved}"[:MAX_ANSWER_PATHS], queued]

    async def _sync(self, known: KnownLibrary) -> list[str]:
        """Re-sync the library's branches.

        Args:
            known: The library.

        Returns:
            Each version's status, or the imports in progress when it has no version yet.
        """
        try:
            synced = await self.sync_library(SyncLibraryCommand(library=known.id))
        except VersionImportingError:
            return await self._busy(known.id, None)
        if not synced.versions:
            return await self._busy(known.id, None)
        return [synced_line(v) for v in synced.versions]

    async def _busy(self, library: str, ref: str | None) -> list[str]:
        """Name the imports of the library (of one ref) that are queued or running.

        Args:
            library: The library ID.
            ref: The version; ``None`` for every one.

        Returns:
            One line per import in progress.
        """
        page = await self.list_library_jobs(
            ListLibraryJobsQuery(
                library=library, state=list(ACTIVE_JOB_STATES), version=ref, limit=MAX_STATUS_JOBS
            )
        )
        return [
            f"already importing: {library}@{cut_ref(job.version or '')}, job {job.id} ({job.state})"
            for job in page.jobs
        ] or [f"nothing to sync: {library} has no version yet and no import in progress"]
