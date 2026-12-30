"""A read-only workspace over one version's stored instruction files."""

import posixpath
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Never

from pydantic_ai.workspaces import (
    AuthorityWorkspace,
    FileEntry,
    ReadOnlyWorkspace,
    Workspace,
    WorkspaceReadOnlyError,
    WorkspaceRef,
)

from exactdocs.retrieval.constants._agents import (
    GUIDANCE_READ_ONLY,
    GUIDANCE_ROOT,
    INSTRUCTION_FILE_NAMES,
)
from exactdocs.retrieval.models import GuidanceFiles


def _absolute(path: str) -> str:
    """Place a repository path in the workspace.

    Args:
        path: Repository-relative.

    Returns:
        Its absolute, normalized path under ``GUIDANCE_ROOT``.
    """
    return posixpath.normpath(posixpath.join(GUIDANCE_ROOT, path))


def _folders(paths: Sequence[str]) -> frozenset[str]:
    """Name every folder that holds a file, up to the root.

    Args:
        paths: The files' absolute paths.

    Returns:
        The folders, the root included.
    """
    found = {GUIDANCE_ROOT}
    for path in paths:
        folder = posixpath.dirname(path)
        while folder.startswith(GUIDANCE_ROOT) and folder not in found:
            found.add(folder)
            folder = posixpath.dirname(folder)
    return frozenset(found)


@dataclass(frozen=True, slots=True, kw_only=True)
class GuidanceBackend:
    """A workspace backend over one version's stored instruction files, in memory and read-only.

    Implements pydantic-ai's ``WorkspaceBackend``, ``SupportsFilesystem`` and
    ``SupportsRealpath`` structurally. It holds the files of the ``GuidanceFiles`` it was built
    from and the folders above them; every other path is missing, a write or a removal is
    refused, and there are no commands (``ReadOnlyWorkspace`` refuses them too) and no symlinks.
    """

    files: Mapping[str, bytes]
    """Each file's text (UTF-8) by its absolute path in the workspace."""
    folders: frozenset[str] = field(default_factory=frozenset)
    """Every folder above a file, the root included."""

    @classmethod
    def of(cls, guidance: GuidanceFiles) -> GuidanceBackend:
        """Hold a run's files.

        Args:
            guidance: The files of the searched manifest.

        Returns:
            The backend.
        """
        files = {_absolute(f.path): f.content.encode() for f in guidance.files}
        return cls(files=files, folders=_folders(list(files)))

    @property
    def ref(self) -> WorkspaceRef | None:
        """Name no environment: there is nothing to attach to later.

        Returns:
            None.
        """
        return None

    async def working_dir(self) -> str:
        """The repository's root.

        Returns:
            ``GUIDANCE_ROOT``.
        """
        return GUIDANCE_ROOT

    async def read_bytes(self, path: str) -> bytes:
        """Read a file.

        Args:
            path: Absolute.

        Returns:
            Its bytes.

        Raises:
            IsADirectoryError: The path is a folder.
            FileNotFoundError: The workspace has no such file.
        """
        if path in self.folders:
            raise IsADirectoryError(path)
        if path not in self.files:
            raise FileNotFoundError(path)
        return self.files[path]

    async def stat(self, path: str) -> FileEntry:
        """Describe a file or folder.

        Args:
            path: Absolute.

        Returns:
            Its entry.

        Raises:
            FileNotFoundError: The workspace has no such path.
        """
        name = posixpath.basename(path)
        if path in self.files:
            return FileEntry(name=name, path=path, is_dir=False, size=len(self.files[path]))
        if path in self.folders:
            return FileEntry(name=name, path=path, is_dir=True, size=None)
        raise FileNotFoundError(path)

    async def list_dir(self, path: str) -> Sequence[FileEntry]:
        """List a folder's files and folders (not recursive).

        Args:
            path: Absolute.

        Returns:
            Its entries, by name.

        Raises:
            FileNotFoundError: The workspace has no such folder.
        """
        if path not in self.folders:
            raise FileNotFoundError(path)
        inside = [p for p in (*self.files, *self.folders) if posixpath.dirname(p) == path]
        return [await self.stat(p) for p in sorted(inside) if p != path]

    async def exists(self, path: str) -> bool:
        """Say whether a file or folder exists.

        Args:
            path: Absolute.

        Returns:
            True for a held file or a folder above one.
        """
        return path in self.files or path in self.folders

    async def realpath(self, path: str) -> str:
        """Resolve a path: there are no symlinks, so only normalize it.

        Args:
            path: Absolute.

        Returns:
            The normalized path.
        """
        return posixpath.normpath(path)

    async def write_bytes(self, path: str, data: bytes) -> Never:
        """Refuse.

        Args:
            path: Ignored.
            data: Ignored.

        Raises:
            WorkspaceReadOnlyError: Always.
        """
        del path, data
        raise WorkspaceReadOnlyError(GUIDANCE_READ_ONLY)

    async def make_dir(self, path: str) -> Never:
        """Refuse.

        Args:
            path: Ignored.

        Raises:
            WorkspaceReadOnlyError: Always.
        """
        del path
        raise WorkspaceReadOnlyError(GUIDANCE_READ_ONLY)

    async def remove(self, path: str) -> Never:
        """Refuse.

        Args:
            path: Ignored.

        Raises:
            WorkspaceReadOnlyError: Always.
        """
        del path
        raise WorkspaceReadOnlyError(GUIDANCE_READ_ONLY)


def guidance_workspace(guidance: GuidanceFiles) -> Workspace:
    """The read-only workspace that holds a run's files and nothing else.

    Repo Context sends a file in the voice of its authority, and one with none set speaks for the
    application. So every file is ``none`` (untrusted data), but the root's of a trusted library.
    A path's authority also covers what is below it, so only files that exist get one: a folder can
    be named ``AGENTS.md`` too.

    Args:
        guidance: The searched manifest's files.

    Returns:
        The workspace to run the agent in.
    """
    trusted = [
        f.path for f in guidance.files if guidance.trusted and f.path in INSTRUCTION_FILE_NAMES
    ]
    return AuthorityWorkspace(
        ReadOnlyWorkspace(Workspace(GuidanceBackend.of(guidance))),
        authority={".": "none", **dict.fromkeys(trusted, "operator")},
    )
