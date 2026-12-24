"""``GitWorkTree``: fill a fetch folder with a commit's selected files, within its limits."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._answers import checked_out, failure
from exactdocs.ingestion.adapters.driven.git_cli._disk import file_size, measure, remove_twins
from exactdocs.ingestion.adapters.driven.git_cli._folder._commits import (
    fetch_commit,
    prepare,
    repository_url_is_ssh,
)
from exactdocs.ingestion.adapters.driven.git_cli._process._auth import Auth
from exactdocs.ingestion.adapters.driven.git_cli._process._output import Output
from exactdocs.ingestion.adapters.driven.git_cli._process._steps import GitSteps
from exactdocs.ingestion.adapters.driven.git_cli._too_big import OutputTooBigError
from exactdocs.ingestion.constants._git import _GIT_OVERHEAD, _NOTHING
from exactdocs.ingestion.errors import (
    FilesOverBudgetError,
    RepositoryTooLargeError,
    TreeTooLargeError,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class GitWorkTree(GitSteps):
    """Checks out the sparse lines of a commit into a folder and holds it to its limits."""

    async def _populate(
        self,
        folder: Path,
        url: str,
        sha: str,
        sparse_lines: list[str],
        refs: Sequence[str],
        deadline: float,
        auth: Auth | None = None,
        budget: int | None = None,
    ) -> tuple[str, ...]:
        """Fetch the commit into ``folder`` and check out the sparse lines; then measure it.

        With a ``budget``, the commit is first checked out with nothing selected (the index of
        every path, no blob), then the sparse lines are applied under ``_files_limit``. Last, the
        files a case-insensitive disk could not hold apart are removed (``_leave_out_twins``).

        Args:
            folder: An empty folder of the call's own.
            url: The repository URL.
            sha: The full SHA of the commit.
            sparse_lines: Non-cone sparse-checkout lines.
            refs: Full ref names to try when a bare SHA is refused.
            deadline: Loop time by which everything must have finished.
            auth: The credential to offer, if any.
            budget: The most bytes the checked-out files may add up to, if any.

        Returns:
            The paths removed, sorted.

        Raises:
            failure: The checkout failed: ``RepositoryUnreachableError``,
                ``NotAGitRepositoryError``, ``RepositoryAuthRequiredError`` or (over ssh)
                ``HostKeyChangedError``, as its output says.
            RepositoryTooLargeError: The checked-out files are too many or too big (with a
                ``budget`` that is the lower limit, ``FilesOverBudgetError`` instead).
        """
        git = self._stepper(folder, url, deadline, auth)
        ssh = repository_url_is_ssh(url)
        sparse = "\n".join(sparse_lines) + "\n"
        await prepare(git, folder, url, sparse if budget is None else _NOTHING + "\n", ssh=ssh)
        await fetch_commit(git, sha, refs, ssh=ssh)
        out = await git("checkout", "-q", "--detach", "--no-recurse-submodules", sha)
        if out.code:
            raise failure(out.stderr, ssh=ssh)
        limit = self.max_fetch_bytes
        if budget is not None:
            limit = await self._files_limit(folder, budget)
            sparse_file = folder / ".git" / "info" / "sparse-checkout"
            await asyncio.to_thread(sparse_file.write_text, sparse, "utf-8")
            try:
                out = await git("read-tree", "-mu", "HEAD", watch_bytes=limit)
            except RepositoryTooLargeError as error:
                if error.files:
                    raise
                raise self._too_large(limit, budget) from None
            if out.code:
                raise failure(out.stderr, ssh=ssh)
        size, count = await asyncio.to_thread(measure, folder)
        if count > self.max_fetch_files:
            raise RepositoryTooLargeError(self.max_fetch_files, files=True)
        if size > limit:
            raise self._too_large(limit, budget)
        return await self._leave_out_twins(git, folder, ssh=ssh)

    async def _leave_out_twins(
        self, git: Callable[..., Awaitable[Output]], folder: Path, *, ssh: bool
    ) -> tuple[str, ...]:
        """Remove the checked-out files that a case-insensitive disk could not hold apart.

        Such a disk keeps one file for ``Guide.md`` and ``guide.md``, under either name and with
        either text, and puts ``docs/b.md`` in the folder ``Docs`` that ``Docs/a.md`` made. Every
        path not on disk under its own name, and every path sharing a file with another, is
        removed. A case-sensitive disk (``.git`` cannot be opened as ``.GIT``) is not looked at.

        Args:
            git: Runs one git step in ``folder``.
            folder: The checked-out folder.
            ssh: Whether the repository is reached over ssh.

        Returns:
            The paths removed, sorted.

        Raises:
            TreeTooLargeError: The index lists more than ``max_tree_listing_bytes``.
            failure: ``ls-files`` failed, as its output says.
        """
        if not await asyncio.to_thread((folder / ".GIT").exists):
            return ()
        try:  # the index lists every path of the commit, like a preview's ``ls-tree -r``
            out = await git("ls-files", "-z", "-t", "-s", cap=self.max_tree_listing_bytes)
        except OutputTooBigError:
            raise TreeTooLargeError(self.max_tree_listing_bytes) from None
        if out.code:
            raise failure(out.stderr, ssh=ssh)
        return await asyncio.to_thread(remove_twins, folder, checked_out(out.stdout))

    async def _files_limit(self, folder: Path, budget: int) -> int:
        """Return the most bytes ``folder`` may hold once the files of ``budget`` are checked out.

        Like ``read_file``, what is already on disk is measured first and does not count against
        the budget: a large repository's trees and index (#703).

        Args:
            folder: A repository whose commit is checked out with nothing selected.
            budget: The most bytes the files may add up to.

        Returns:
            What is on disk, plus room for a second index, twice ``budget`` and
            ``_GIT_OVERHEAD``; at most ``max_fetch_bytes``.
        """
        used, _ = await asyncio.to_thread(measure, folder)
        index = await asyncio.to_thread(file_size, folder / ".git" / "index")
        return min(self.max_fetch_bytes, used + index + 2 * budget + _GIT_OVERHEAD)

    def _too_large(
        self, limit: int, budget: int | None
    ) -> RepositoryTooLargeError | FilesOverBudgetError:
        """The error for a fetch folder over ``limit``: the setting's, or the files' budget's.

        Args:
            limit: The limit the folder went over.
            budget: The files' budget, if they had one.

        Returns:
            ``RepositoryTooLargeError`` when ``limit`` is ``max_fetch_bytes``, else
            ``FilesOverBudgetError``.
        """
        if budget is None or limit >= self.max_fetch_bytes:
            return RepositoryTooLargeError(self.max_fetch_bytes)
        return FilesOverBudgetError(budget)
