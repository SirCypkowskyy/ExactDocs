"""Find the git adapters: the system ``git``, and the GitHub App whose tokens it may use.

- ``_system``: locates ``git``, limits it as the settings say, and fills in what a caller left out.
- ``_github_app``: builds the GitHub App private repositories are read with, when one is configured.
- ``_wired``: what ``wire_git`` returns.
"""

from exactdocs.bootstrap._wire.git._github_app import wire_github_app
from exactdocs.bootstrap._wire.git._system import wire_git

__all__ = ["wire_git", "wire_github_app"]
