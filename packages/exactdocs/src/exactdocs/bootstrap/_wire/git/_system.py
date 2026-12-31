"""Find the system ``git`` and limit it as the settings say."""

import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.git._github_app import wire_github_app
from exactdocs.bootstrap._wire.git._wired import WiredGit
from exactdocs.bootstrap.constants import KNOWN_HOSTS_FILE, WORK_DIR
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import is_postgres
from exactdocs.bootstrap.storage.workdirs import new_work_root
from exactdocs.ingestion.adapters.driven.git_cli import GitCli, MissingGit
from exactdocs.ingestion.adapters.driven.github_app import GitHubAppGit
from exactdocs.ingestion.adapters.driven.known_hosts import seed_known_hosts
from exactdocs.ingestion.errors import GitNotInstalledError
from exactdocs.ingestion.ports.driven import (
    GitGateway,
    GitPorts,
    GitRemote,
    RenameSource,
    RepositoryFiles,
    RepositoryTree,
)

type SystemGit = GitCli | MissingGit
"""The system ``git``, or what stands in for it when none is installed."""

logger = logging.getLogger(__name__)


def locate_git(settings: Settings, work_root: Path) -> SystemGit:
    """Return the system ``git``, or ``MissingGit`` (logged) when none is installed.

    Args:
        settings: The instance's settings.
        work_root: The folder its fetches work in.

    Returns:
        The git adapter.
    """
    try:
        seed_known_hosts(settings.data_dir / KNOWN_HOSTS_FILE)
        git: SystemGit = GitCli.locate(
            work_root=work_root,
            known_hosts=settings.data_dir / KNOWN_HOSTS_FILE,
            network=outbound_network(settings.outbound),  # git's proxy, NO_PROXY, CA bundle (#538)
            max_tree_listing_bytes=settings.max_tree_listing_bytes,
            max_fetch_files=settings.max_fetch_files,
            max_fetch_bytes=settings.max_fetch_bytes,
        )
    except GitNotInstalledError as exc:
        logger.warning("%s", exc)
        git = MissingGit()
    return git


def wire_git(
    settings: Settings,
    engine: AsyncEngine,
    *,
    remote: GitRemote | None,
    gateway: GitGateway | None,
    renames: RenameSource | None,
    tree: RepositoryTree | None,
    files: RepositoryFiles | None,
) -> WiredGit:
    """Fill in the git adapters a caller did not hand in with the system ``git``.

    On SQLite fetches work in ``<data dir>/work``; on PostgreSQL, where processes may share the
    data directory, in a folder of this process's own (``workdirs.py``). With a ``remote``, a
    ``gateway`` and a ``tree`` given, no system ``git`` is looked for. With a GitHub App
    configured, the system ``git`` reads its libraries with the tokens it issues.

    Args:
        settings: The instance's settings.
        engine: The app's database.
        remote: Lists refs, if given.
        gateway: Fetches repositories, if given (then renames are only detected when
            ``renames`` is given too).
        renames: Detects renamed articles, if given.
        tree: Reads one commit's tree, if given.
        files: Reads instruction files, if given.

    Returns:
        The adapters, and the work folder ``running()`` holds on PostgreSQL (else ``None``).
    """
    app = wire_github_app(settings)
    if remote is not None and gateway is not None and tree is not None:
        return WiredGit(
            remote=remote,
            gateway=gateway,
            renames=renames,
            tree=tree,
            files=files,
            github_app=app,
        )
    work_root, owner = settings.data_dir / WORK_DIR, None
    if is_postgres(engine):
        work_root = owner = new_work_root(work_root)
    git: GitPorts = locate_git(settings, work_root)
    if app is not None:
        git = GitHubAppGit(git=git, app=app)
    return WiredGit(
        remote=remote or git,
        gateway=gateway or git,
        renames=renames or (git if gateway is None else None),
        tree=tree or git,
        files=files or git,
        github_app=app,
        work_owner=owner,
    )
