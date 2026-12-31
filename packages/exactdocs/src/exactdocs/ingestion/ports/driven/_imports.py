"""What an import runs with: git's files, the chunker, its handler, steps and locks."""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Protocol

from exactdocs.ingestion.models import (
    ArticleChunk,
    ChunkingConfig,
    Credential,
    FetchedFile,
    GitRename,
    Job,
    ParsedArticle,
    PathSelection,
    RepositoryUrl,
)
from exactdocs.ingestion.ports.driven._repositories import GitRemote, RepositoryTree
from exactdocs.ingestion.ports.driven._stored_jobs import JobProgress


class Checkpoints(Protocol):
    """Durable steps: what a job did before a crash is not done again when it resumes."""

    async def step[T](self, name: str, run: Callable[[], Awaitable[T]], /) -> T:
        """Return what ``run`` returns, running it at most once per job to completion.

        A job that resumes after a crash gets the results of the steps it completed before,
        in the same order and without running them; the first step it had not completed runs
        again from its start. A job must therefore take the same steps in the same order on
        every run, and a step must be safe to run twice (its writes keyed by content). Results
        are stored, so they must be plain, picklable data.

        Args:
            name: The step's name, unique within the job.
            run: Runs the step.

        Returns:
            What ``run`` returned, now or on the run that completed the step.
        """
        ...


class JobHandler(Protocol):
    """Runs jobs of one kind. Raising fails the job; the error text is shown to users."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Run the job from the beginning.

        Args:
            job: The job, in the ``running`` state.
            progress: Where the job reports its progress and problems.
        """
        ...


class RecoveryHook(Protocol):
    """Cleans up after a job of one kind that was ``running`` when the app stopped."""

    async def __call__(self, job: Job, /) -> None:
        """Undo what the interrupted run left half done.

        Args:
            job: The job that was interrupted.
        """
        ...


class GitGateway(Protocol):
    """Fetch the files of one commit: shallow, without unselected blobs, into a managed folder."""

    def fetch(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        selection: PathSelection,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> AbstractAsyncContextManager[Path]:
        """Check out ``commit_sha``: only the files ``selection`` may pick, plus the root README.

        Use as ``async with gateway.fetch(...) as folder``. The folder is private to this call and
        is removed on exit, also when the body or the fetch failed. It is a git work tree with no
        history: nothing older than the commit is fetched. ``refs`` (full names such as
        ``refs/tags/v1``) are tried only when the server refuses a request for a bare SHA.

        The files must be checked out verbatim (no eol, filter or encoding conversion): the import
        derives each file's git blob SHA from the bytes it reads.
        ``credential`` is offered to the repository's own host only, never in the URL or the
        command line. Never prompts, runs hooks or follows submodules. Raises
        ``RepositoryUnreachableError`` (including a timeout), ``RepositoryAuthRequiredError``,
        ``NotAGitRepositoryError``, ``CommitUnavailableError``, ``HostKeyChangedError`` or
        ``RepositoryTooLargeError``.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit to check out.
            selection: Which files to check out.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            An async context manager that yields the folder of the checked-out files.
        """
        ...

    def fetch_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> AbstractAsyncContextManager[Path]:
        """Check out exactly these repository paths of ``commit_sha`` (the files that exist).

        Like ``fetch`` (same folder rules, verbatim files, credentials, errors), but nothing else
        is checked out, not even the README, and the download is bounded by ``max_bytes``:
        ``FilesOverBudgetError`` when a server sends more. What the repository needs besides the
        files (its trees, its index) does not count against ``max_bytes``. The fetch limits still
        hold: ``RepositoryTooLargeError``, naming the setting, when one is hit first. Paths are
        literal, never patterns. A path the commit does not have is simply absent from the folder.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit.
            paths: Literal repository paths.
            max_bytes: The most bytes the download may bring in.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            An async context manager that yields the folder of the checked-out files.
        """
        ...

    def left_out(self, folder: Path) -> Sequence[str]:
        """The paths ``fetch`` or ``fetch_files`` checked out but could not keep in ``folder``.

        A disk that folds letter case cannot hold ``Guide.md`` and ``guide.md`` apart, nor
        ``docs/b.md`` next to ``Docs/a.md``: such paths are absent from the folder rather than
        present under another file's name or with another file's text. Empty on a case-sensitive
        disk.

        Args:
            folder: The folder of a ``fetch`` or ``fetch_files`` still open.

        Returns:
            The repository paths left out.
        """
        ...


class RepositoryFiles(Protocol):
    """Read a few files of one commit by path, each on its own (the instruction files, RET-08)."""

    async def read_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Mapping[str, FetchedFile]:
        """Read these literal repository paths of ``commit_sha``, at most ``max_bytes`` each.

        Only the commit's trees are fetched, then each existing file's blob. A path the commit
        does not have is left out. One that is too big, not a regular file, or a link that does
        not lead (in one hop, inside the repository) to a regular file has a ``problem`` and a
        ``code``, and the others are still read; a link that does is read as its target. Runs
        under an import's fetch slot. ``refs`` and ``credential`` are as in ``GitGateway.fetch``;
        raises what it raises.

        Args:
            repository: The repository.
            commit_sha: The pinned commit.
            paths: Literal repository paths.
            max_bytes: The most one file may be.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            What was found, by path; a path the commit does not have is left out.
        """
        ...


class RenameSource(Protocol):
    """Ask git which files were moved between two commits, cheaply."""

    async def renames(
        self,
        repository: RepositoryUrl,
        old_sha: str,
        new_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Sequence[GitRename]:
        """Return the article files (``.md``, ``.mdx``, ``.rst``, ``.txt``) git sees as renamed.

        Only the two commits' trees are fetched (no history, no blobs); git then asks for the
        few blobs that renames with edits need to be told apart. Everything is bounded: one
        fetch slot, its own deadline, a size cap and git's rename limit (which bounds CPU; the
        download is bounded by the size cap and the deadline). Raises what
        ``GitGateway.fetch`` raises (callers treat any failure as "no renames known").
        ``refs`` are tried only when the server refuses a request for a bare SHA.

        Args:
            repository: The repository.
            old_sha: The commit the version served before.
            new_sha: The commit it serves now.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            Each rename, old path to new path, with how similar the two files are.
        """
        ...


class Chunker(Protocol):
    """Cuts a parsed article into chunks at its headings, never inside a code block or table."""

    @property
    def config_hash(self) -> str:
        """Key for chunk sets: changes with the chunker's config, its version and the parser's."""
        ...

    def configured(self, config: ChunkingConfig) -> Chunker:
        """Return a chunker that cuts with a library's ``config`` (its own ``config_hash``).

        Raises ``InvalidChunkingConfigError`` for a ``config.chunker`` it does not provide.

        Args:
            config: The library's chunking settings.

        Returns:
            A chunker for that config; this one is unchanged.
        """
        ...

    def chunk(self, article: ParsedArticle) -> Sequence[ArticleChunk]:
        """Return the chunks in reading order; their contents joined are ``article.body``.

        An empty body has no chunks. This is CPU-bound and synchronous: the import use case
        should call it through ``asyncio.to_thread``. ``max_chars`` bounds a chunk only where
        a heading allows a cut: a section without deeper headings stays whole, however long.
        ``max_section_chars`` also splits such a section between its top-level blocks; only a
        single block longer than it makes a longer chunk.

        Args:
            article: The parsed article.

        Returns:
            The chunks, in order.
        """
        ...


class LibraryLocks(Protocol):
    """One lock per library: work under it never overlaps other work under the same library's.

    ``TagLocks`` (in-process ``asyncio.Lock`` objects) is enough while one process runs jobs
    and serves the API; processes sharing a database need a lock that database holds for them
    (a PostgreSQL advisory lock per library). Each purpose (re-tagging, settings edits) has its
    own object, so they never wait on each other.
    """

    def of(self, library: str) -> AbstractAsyncContextManager[None]:
        """Return the lock of ``library`` (`/owner/repo`, any letter case), to ``async with``.

        Args:
            library: The library's ID.

        Returns:
            An async context manager that holds the lock while it is entered.
        """
        ...


class GitPorts(GitRemote, GitGateway, RepositoryTree, RenameSource, RepositoryFiles, Protocol):
    """Every git port at once, as the system ``git`` provides them."""
