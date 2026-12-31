"""What ``wire_github_app`` returns: the GitHub App, and what an admin connects one with."""

from dataclasses import dataclass, field

import httpx2

from exactdocs.ingestion.ports.driven import GitHubApp, GitHubAppRegistrar, GitHubAppStore


@dataclass(frozen=True, slots=True, kw_only=True)
class WiredGitHubApp:
    """The app, and what an admin connects one with."""

    app: GitHubApp
    """Reads repositories: as the configured app, or one of those stored now."""
    store: GitHubAppStore
    """Where the apps connected in the web UI are kept."""
    registrar: GitHubAppRegistrar
    """Gets to know an app before it is stored."""
    client: httpx2.AsyncClient = field(repr=False)
    """Calls GitHub; ``running()`` closes it."""
