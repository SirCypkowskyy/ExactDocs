"""What ``wire_git`` returns: the git adapters, and the work folder they fetch in."""

from dataclasses import dataclass
from pathlib import Path

from exactdocs.ingestion.adapters.driven.github_app import GitHubAppReader
from exactdocs.ingestion.ports.driven import (
    GitGateway,
    GitRemote,
    RenameSource,
    RepositoryFiles,
    RepositoryTree,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class WiredGit:
    """The git adapters: the caller's own, and the system ``git`` for the rest."""

    remote: GitRemote
    """Lists refs."""
    gateway: GitGateway
    """Fetches repositories."""
    renames: RenameSource | None
    """Detects renamed articles; ``None`` with a gateway that is not the system ``git``."""
    tree: RepositoryTree
    """Reads one commit's tree."""
    files: RepositoryFiles | None
    """Reads instruction files."""
    github_app: GitHubAppReader | None
    """The GitHub App; ``None`` when none is configured."""
    work_owner: Path | None = None
    """On PostgreSQL: the work folder ``running()`` holds."""
