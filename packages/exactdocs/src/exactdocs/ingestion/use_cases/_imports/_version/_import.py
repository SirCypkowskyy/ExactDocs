"""``ImportVersionUseCase``: a whole version or nothing."""

from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from functools import partial

from exactdocs.ingestion.constants import (
    CONTEXT7_FILE,
    DEFAULT_IMPORT_BATCH_FILES,
    DEFAULT_MAX_ARTICLE_BYTES,
    DEFAULT_MAX_IMAGE_BYTES,
    DEFAULT_MAX_IMAGES_BYTES,
    DEFAULT_MAX_IMPORT_BYTES,
)
from exactdocs.ingestion.errors import (
    ImportNotPinnedError,
    NoArticlesError,
    RepositoryAuthRequiredError,
)
from exactdocs.ingestion.models import ImportedVersion, Job, ProblemCode, RefKind
from exactdocs.ingestion.ports.driven import (
    Checkpoints,
    Chunker,
    ChunkIndex,
    CredentialVault,
    GitGateway,
    GuidancePolicy,
    JobProgress,
    LibraryLocks,
    LibraryLogos,
    LibrarySources,
    RenameSource,
    RepositoryFiles,
    StoredArticleSource,
    VersionPublisher,
)
from exactdocs.ingestion.use_cases._failures import read_failure
from exactdocs.ingestion.use_cases._imports._markup import MarkupReaders
from exactdocs.ingestion.use_cases._imports._reading._checkout import Checkout
from exactdocs.ingestion.use_cases._imports._reading._selection import list_selected
from exactdocs.ingestion.use_cases._imports._version._articles import ArticleBatches
from exactdocs.ingestion.use_cases._imports._version._assets import CheckoutAssets
from exactdocs.ingestion.use_cases._imports._version._images import OutsideImages
from exactdocs.ingestion.use_cases._imports._version._instructions import InstructionFiles
from exactdocs.ingestion.use_cases._imports._version._publication import VersionPublication
from exactdocs.ingestion.use_cases._imports._version._reading import BatchReader
from exactdocs.ingestion.use_cases._imports._version._renames import VersionRenames
from exactdocs.ingestion.use_cases._jobs._execution._fixed import same
from exactdocs.ingestion.use_cases._jobs._execution._no_checkpoints import NoCheckpoints
from exactdocs.ingestion.use_cases._libraries._locks import TagLocks
from exactdocs.ingestion.use_cases._repositories._refs import full_refs


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportVersionUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.IMPORT``: a whole version or nothing.

    Fetch the pinned commit, read every selected file, parse those no earlier import stored (the
    same path, blob and ``PARSER_VERSION``: the others are taken from ``stored``, their tags
    derived again), chunk the blobs no earlier import chunked, store everything as a pending
    manifest, index its chunks, then activate it.
    Readers see the previous state until the last step; any failure (also a cancellation)
    discards what was stored, so a version never shows half of its articles.

    Images the articles reference (``![](img/a.png)``) are imported too: the ones the first
    checkout already holds are read from it, the others (outside the selected paths) are fetched
    in a second, literal-path checkout bounded by ``max_images_bytes``. Each is sniffed (PNG,
    JPEG, GIF, WebP, SVG), at most ``max_image_bytes`` big, and the version keeps at most
    ``MAX_IMAGES`` / ``max_images_bytes`` of them; any other image is listed as a problem and the
    import goes on.

    Images are held as bytes until stored, then again in the bridge's DTOs, the SQL parameters and
    the sorted manifest: budget about 8 x ``max_images_bytes`` per job at the peak, twice with
    two jobs at once (the 32 MiB default is a few hundred MiB).

    Memory: the selected text of the version is held in memory until it is stored, and again as
    chunks, as DTOs in the bridges and as SQL parameters, so a job needs several times
    ``max_import_bytes`` at its peak (and the worker runs two jobs at once). The budget makes the
    import fail with a clear error instead of the process being killed. Batched storing (the
    catalog would need an "append to a pending manifest" step) would lift the limit.
    """

    gateway: GitGateway
    """Fetches the pinned commit's files."""
    chunker: Chunker
    """Cuts articles; configured with the library's chunking."""
    sources: LibrarySources
    """Where the library's repository, settings and versions are read."""
    versions: VersionPublisher
    """Stores, activates or discards the version's manifest."""
    index: ChunkIndex
    """Where the version's chunks are stored."""
    vault: CredentialVault
    """Where the library's credential is kept."""
    max_article_bytes: int = DEFAULT_MAX_ARTICLE_BYTES
    """The most bytes one article may have; a bigger one is skipped."""
    max_import_bytes: int = DEFAULT_MAX_IMPORT_BYTES
    """The most bytes of text the version's articles may add up to."""
    max_image_bytes: int = DEFAULT_MAX_IMAGE_BYTES
    """The most bytes one image may have."""
    max_images_bytes: int = DEFAULT_MAX_IMAGES_BYTES
    """The most bytes the version's images may add up to."""
    refresh: bool = False
    """Re-import a version the catalog has: fail, not re-create it, if it was removed."""
    renames: RenameSource | None = None
    """Where renames come from; without it none are detected. Never a reason to fail."""
    stored: StoredArticleSource | None = None
    """What earlier imports stored; without it every file is parsed."""
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
    """Makes the steps durable: a resumed import skips the files it had parsed and chunked."""
    batch_files: int = DEFAULT_IMPORT_BATCH_FILES
    """Files parsed and chunked per durable step."""
    tag_locks: LibraryLocks = field(default_factory=TagLocks)
    """Shared with ``TagArticleUseCase``: see there."""
    guidance: GuidancePolicy | None = None
    """Says whether the library keeps its instruction files (RET-08); without it none are kept."""
    files: RepositoryFiles | None = None
    """Reads the instruction files (RET-08); without it none are kept."""
    markup: MarkupReaders
    """Read articles in other markups (without a converter one is skipped) and the README (#887)."""
    logos: LibraryLogos | None = None
    """Keeps the default version's logo (#504); without it (or ``files``) none is looked for."""

    @property
    def _publication(self) -> VersionPublication:
        """What publishes the version and offers its text, rules and logo, on these adapters."""
        return VersionPublication(
            versions=self.versions,
            index=self.index,
            tag_locks=self.tag_locks,
            files=self.files,
            logos=self.logos,
        )

    @property
    def _root_assets(self) -> CheckoutAssets:
        """What reads the README, ``context7.json`` and the images, within this import's limits."""
        return CheckoutAssets(
            markup=self.markup,
            max_article_bytes=self.max_article_bytes,
            max_image_bytes=self.max_image_bytes,
            max_images_bytes=self.max_images_bytes,
        )

    @property
    def _rename_finder(self) -> VersionRenames:
        """What finds the version's renames and renews the newer ones', on these adapters."""
        return VersionRenames(
            sources=self.sources,
            renames=self.renames,
            versions=self.versions,
            index=self.index,
            tag_locks=self.tag_locks,
        )

    @property
    def _image_fetch(self) -> OutsideImages:
        """What fetches the images outside the selection, with this import's steps."""
        return OutsideImages(gateway=self.gateway, checkpoints=self.checkpoints)

    @property
    def _instruction_files(self) -> InstructionFiles:
        """What keeps the instruction files, with this import's steps."""
        return InstructionFiles(
            guidance=self.guidance, files=self.files, checkpoints=self.checkpoints
        )

    @property
    def _batches(self) -> ArticleBatches:
        """What parses and chunks the files, with this import's steps and budgets."""
        return ArticleBatches(
            checkpoints=self.checkpoints,
            batch_files=self.batch_files,
            index=self.index,
            stored=self.stored,
            reader=BatchReader(
                gateway=self.gateway,
                markup=self.markup,
                max_article_bytes=self.max_article_bytes,
                max_import_bytes=self.max_import_bytes,
            ),
        )

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Run the import, skipping the steps a run before a crash completed; raising fails it.

        The steps, in order: list the selected files; parse and chunk them ``batch_files`` at a
        time; read the README and the images; fetch the images outside the selection; detect
        renames; publish. Each one's result is a checkpoint, so a resumed import starts at the
        first step it had not finished. The commit is fetched only when a step needs its files
        (a resume that only has publishing left fetches nothing). Every step is safe to run
        again: it reads the pinned commit, and what it stores is keyed by content.

        Args:
            job: The import job, pinned to a version and a commit.
            progress: Where the job reports, counting files.

        Raises:
            ImportNotPinnedError: The job names no version or no commit.
            read_failure: The repository wanted a login: ``NotAGitRepositoryError`` when no
                credential was sent, else ``RepositoryAuthRequiredError``.
            NoArticlesError: No file of the commit matches the library's paths.
        """
        if job.version is None or job.commit_sha is None:
            raise ImportNotPinnedError
        source = await self.sources.get(job.library)
        # Unreadable or for another host: CredentialsRequiredError fails the job.
        credential = await self.vault.load(job.library, source.url.credential_scope)
        # A job queued without a kind is imported as a bare commit: the SHA is what is fetched.
        refs = full_refs(job.ref_kind or RefKind.COMMIT, job.version)
        step = self.checkpoints.step
        # A step of its own: a resumed import cuts and labels its chunks with the config its
        # first run read, even if the library's chunking was edited in between.
        chunker = self.chunker.configured(
            await step("read the chunking settings", partial(same, source.chunking))
        )
        try:
            async with AsyncExitStack() as stack:
                checkout = Checkout(
                    fetch=lambda: self.gateway.fetch(
                        source.url,
                        str(job.commit_sha),
                        source.selection,
                        refs=refs,
                        credential=credential,
                    ),
                    stack=stack,
                )
                paths = await step(
                    "list the selected files", lambda: list_selected(self.gateway, checkout, source)
                )
                articles, wanted = await self._batches.read(
                    checkout, job.library, job.version, paths, source, chunker, progress
                )
                readme, context7, taken = await step(
                    "read the README, context7.json and the images",
                    lambda: self._root_assets.read(checkout, wanted),
                )
        except RepositoryAuthRequiredError as error:
            raise read_failure(error, credential) from error
        if not articles:
            raise NoArticlesError
        for note in context7.notes():
            await progress.problem(CONTEXT7_FILE, ProblemCode.CONTEXT7, note)
        # After the fetch above has given its slot back: a second slot held while waiting for one
        # could deadlock two imports.
        images = await self._image_fetch.add(job, source, credential, taken, progress)
        renamed_from, renames = await step(
            "detect renames",
            lambda: self._rename_finder.detect(job, source, credential, refs, articles),
        )
        await step(
            "publish",
            partial(
                self._publication.publish,
                ImportedVersion(
                    library=job.library,
                    ref=job.version,
                    kind=job.ref_kind or RefKind.COMMIT,
                    commit_sha=job.commit_sha,
                    config_hash=chunker.config_hash,
                    articles=tuple(articles),
                    images=images,
                    refresh=self.refresh,
                    renamed_from=renamed_from,
                    renames=renames,
                    origin=job.origin,
                    # After "detect renames": a step of its own, run before "publish".
                    instructions=await self._instruction_files.keep(
                        job, source, credential, paths, progress
                    ),
                ),
            ),
        )
        # Not a step: it never fails the import, reads what is imported now and replaces whole
        # maps, so running it again after a crash is the right thing to do.
        await self._rename_finder.renew_newer(
            job, job.ref_kind or RefKind.COMMIT, source, credential, refs
        )
        await self._publication.describe(job.library, job.version, readme, context7)
        await self._publication.logo(job, source, credential, readme)
