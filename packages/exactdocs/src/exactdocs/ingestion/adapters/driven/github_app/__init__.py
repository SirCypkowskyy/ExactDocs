"""The instance's GitHub App: short-lived tokens instead of a person's.

``GitHubAppReader`` implements the ``GitHubApp`` port over GitHub's REST API: it signs a JWT with
the app's private key and exchanges it for an installation token that reads one repository.
``GitHubAppGit`` puts such a token in place of a library's ``GitHubAppAccess`` before the system
``git`` runs. The key and the tokens stay in memory and are never logged.
"""

from exactdocs.ingestion.adapters.driven.github_app._api import GitHubAppApi
from exactdocs.ingestion.adapters.driven.github_app._git import GitHubAppGit
from exactdocs.ingestion.adapters.driven.github_app._keys import read_private_key
from exactdocs.ingestion.adapters.driven.github_app._reader import GitHubAppReader

__all__ = ["GitHubAppApi", "GitHubAppGit", "GitHubAppReader", "read_private_key"]
