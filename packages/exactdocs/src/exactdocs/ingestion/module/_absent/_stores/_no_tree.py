"""No repository tree: no git preview."""

from typing import Never

from exactdocs.ingestion.errors import GitNotInstalledError


class NoTree:
    """The default ``tree`` of ``build``: no git to list a commit with.

    (Not ``MissingGit``: the core does not import adapters.)
    """

    async def list_files(self, repository: object, commit_sha: str, **_: object) -> Never:
        """Refuse: there is no git.

        Args:
            repository: The repository.
            commit_sha: The commit.
            **_: The port's other arguments.

        Raises:
            GitNotInstalledError: Always.
        """
        del repository, commit_sha
        raise GitNotInstalledError

    async def read_file(self, repository: object, commit_sha: str, path: str, **_: object) -> Never:
        """Refuse: there is no git.

        Args:
            repository: The repository.
            commit_sha: The commit.
            path: The file's name.
            **_: The port's other arguments.

        Raises:
            GitNotInstalledError: Always.
        """
        del repository, commit_sha, path
        raise GitNotInstalledError
