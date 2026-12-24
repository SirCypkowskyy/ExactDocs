"""Find the system ``git`` and limit it as the settings say."""

import logging
from pathlib import Path

from exactdocs.bootstrap.constants import KNOWN_HOSTS_FILE
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion.adapters.driven.git_cli import GitCli, MissingGit
from exactdocs.ingestion.adapters.driven.known_hosts import seed_known_hosts
from exactdocs.ingestion.errors import GitNotInstalledError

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
