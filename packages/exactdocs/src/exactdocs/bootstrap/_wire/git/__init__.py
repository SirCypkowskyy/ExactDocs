"""Find the git adapters: the system ``git``, and the GitHub App whose tokens it may use.

- ``_system``: locates ``git``, limits it as the settings say, and fills in what a caller left out.
- ``_github_app``: builds the GitHub App private repositories are read with: configured, or stored.
- ``_configured_app``: opens an app, and reads the key of the one the settings name.
- ``_wired``, ``_wired_app``: what ``wire_git`` and ``wire_github_app`` return.
"""

from exactdocs.bootstrap._wire.git._github_app import wire_github_app
from exactdocs.bootstrap._wire.git._system import wire_git
from exactdocs.bootstrap._wire.git._wired_app import WiredGitHubApp

__all__ = ["WiredGitHubApp", "wire_git", "wire_github_app"]
