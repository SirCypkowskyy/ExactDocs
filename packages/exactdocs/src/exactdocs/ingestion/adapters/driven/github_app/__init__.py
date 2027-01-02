"""The instance's GitHub Apps: short-lived tokens instead of a person's.

``GitHubAppReader`` reads as one app over GitHub's REST API: it signs a JWT with the app's private
key and exchanges it for an installation token that reads one repository. ``ConnectedGitHubApps``
implements the ``GitHubApp`` port with the reader that fits a repository, for the configured app
and those the store holds now. ``GitHubAppApiRegistrar`` gets to know an app before it is stored.
``GitHubAppGit`` puts such a token in place of a library's ``GitHubAppAccess`` before the system
``git`` runs. The tokens stay in memory; neither they nor the key are ever logged.
"""

from exactdocs.ingestion.adapters.driven.github_app._api import GitHubAppApi
from exactdocs.ingestion.adapters.driven.github_app._git import GitHubAppGit
from exactdocs.ingestion.adapters.driven.github_app._instance import ConnectedGitHubApps
from exactdocs.ingestion.adapters.driven.github_app._keys import read_private_key
from exactdocs.ingestion.adapters.driven.github_app._opener import GitHubAppOpener
from exactdocs.ingestion.adapters.driven.github_app._reader import GitHubAppReader
from exactdocs.ingestion.adapters.driven.github_app._registrar import GitHubAppApiRegistrar

__all__ = [
    "ConnectedGitHubApps",
    "GitHubAppApi",
    "GitHubAppApiRegistrar",
    "GitHubAppGit",
    "GitHubAppOpener",
    "GitHubAppReader",
    "read_private_key",
]
