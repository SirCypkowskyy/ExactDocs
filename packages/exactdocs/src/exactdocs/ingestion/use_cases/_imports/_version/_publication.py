"""How an import publishes its version, then offers the catalog its text, rules and logo."""

import asyncio
import logging
from dataclasses import dataclass

from exactdocs.ingestion.constants import MAX_LOGO_BYTES
from exactdocs.ingestion.models import (
    Context7Config,
    Credential,
    ImportedVersion,
    ImportSource,
    Job,
    ReadmeSummary,
    RefKind,
    logo_candidates,
    pick_logo,
)
from exactdocs.ingestion.ports.driven import (
    ChunkIndex,
    LibraryLocks,
    LibraryLogos,
    RepositoryFiles,
    VersionPublisher,
)
from exactdocs.ingestion.use_cases._activation import activate
from exactdocs.ingestion.use_cases._imports._context7 import Context7Read
from exactdocs.ingestion.use_cases._repositories._refs import full_refs
from exactdocs.ingestion.use_cases._shielded import discard_shielded
from exactdocs_kernel import DomainError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionPublication:
    """Publishes a version whole or not at all, then offers its text, rules and logo."""

    versions: VersionPublisher
    """Stores, activates or discards the version's manifest; takes its text and rules."""
    index: ChunkIndex
    """Where the version's chunks are stored."""
    tag_locks: LibraryLocks
    """Shared with ``TagArticleUseCase``: see there."""
    files: RepositoryFiles | None
    """Reads the logo candidates; without it none is looked for."""
    logos: LibraryLogos | None
    """Keeps the default version's logo (#504); without it none is looked for."""

    async def publish(self, version: ImportedVersion) -> None:
        """Store the version as a pending manifest, index its chunks, then activate it.

        Any failure after the store discards what this run stored. What a run killed halfway
        left pending is discarded by the recovery hook before the job resumes.

        Args:
            version: The imported version.
        """
        manifest_id: str | None = None
        try:
            manifest_id = await self.versions.store(version)
            await self.index.index(manifest_id, version)
            await activate(self.versions, self.index, self.tag_locks, version.library, manifest_id)
        except BaseException:
            await discard_shielded(self.versions, self.index, version.library, manifest_id)
            raise

    async def describe(
        self, library: str, ref: str, readme: ReadmeSummary, context7: Context7Read
    ) -> None:
        """Offer the version's text and rules; ``context7.json`` wins over the README (LIB-07).

        The version is live now: a catalog that cannot take them must not fail it. The catalog
        keeps a user's edits over both.

        Args:
            library: The library ID.
            ref: The version's ref.
            readme: What the root README says.
            context7: What reading ``context7.json`` gave.
        """
        config = context7.config or Context7Config()
        try:
            await self.versions.describe(
                library=library,
                ref=ref,
                title=config.project_title or readme.title,
                description=config.description or readme.description,
                rules=config.rules,
            )
        except Exception:
            log.exception("could not apply the README of %s %s", library, ref)

    async def logo(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        readme: ReadmeSummary,
    ) -> None:
        """Find the default version's logo and offer it to the catalog (#504); never raises.

        Only an import of the version that is the library's default now looks: the README's
        logo images, then the conventional files (``logo_candidates``), are read from the pinned
        commit (``RepositoryFiles``, also outside the selected paths, at most ``MAX_LOGO_BYTES``
        each), and the first one ``check_logo`` keeps is offered; none is offered as ``None``,
        which removes the library's logo. The version is live already: whatever goes wrong
        (the remote, the catalog) is logged and the library keeps the logo it had. Not a step:
        it reads what is imported now and replaces the logo as a whole, so a resumed import
        simply does it again.

        Args:
            job: The import, pinned to a version and a commit.
            source: The library's repository.
            credential: Its credential, if any.
            readme: What the root README says, with its logo images.
        """
        if self.logos is None or self.files is None or not job.version or not job.commit_sha:
            return
        try:
            if not await self.logos.wants_logo(job.library, job.version):
                return
            candidates = logo_candidates(readme.logos, source.url)
            found = await self.files.read_files(
                source.url,
                job.commit_sha,
                candidates,
                max_bytes=MAX_LOGO_BYTES,
                refs=full_refs(job.ref_kind or RefKind.COMMIT, job.version),
                credential=credential,
            )
            logo = await asyncio.to_thread(pick_logo, candidates, found)
            await self.logos.offer_logo(library=job.library, ref=job.version, logo=logo)
        except DomainError as error:  # expected: unreachable, auth, the library removed, ...
            log.warning("no logo for %s %s: %s", job.library, job.version, type(error).__name__)
        except Exception:  # a logo is never a reason to fail an import
            log.exception("no logo for %s %s", job.library, job.version)
