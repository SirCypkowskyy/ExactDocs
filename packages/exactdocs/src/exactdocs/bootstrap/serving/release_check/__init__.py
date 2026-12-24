"""The release check (#736): tell operators when a newer stable ExactDocs release exists.

Off by default: with it off, nothing is asked of anyone. ``update_check`` in the settings
(``EXACTDOCS_UPDATE_CHECK``, ``update_check`` in ``exactdocs.toml``) switches it on or off for
good; unset, an operator switches it in the web UI, and the choice is kept in the database so
every process of the instance follows it.

When on, a server asks PyPI's JSON API for the package's latest version at most once a day (the
time of the last request is kept in the database, so restarts and other processes do not ask
again), through the instance's outbound proxy and CA bundle (``routed_transport``, as every other
outbound client), with a 5-second timeout and no header but ``User-Agent: ExactDocs/<version>``.
A failure is logged at ``INFO`` and changes nothing. Versions are compared as PEP 440 versions:
a development or local build, and a build newer than the latest release, show nothing, and a
pre-release is never offered.

- ``_check``: when to ask, how, and doing it in the background. ``_versions``: is it newer?
- ``_state``, ``_table``: the row it is kept in.
- ``_routes``: the operators' routes. ``_command``, ``_report``, ``_errors``: what they take and
  answer.
"""

from exactdocs.bootstrap.serving.release_check._check import ReleaseCheck, checking
from exactdocs.bootstrap.serving.release_check._command import ReleaseCheckIn
from exactdocs.bootstrap.serving.release_check._errors import ReleaseCheckConfiguredError
from exactdocs.bootstrap.serving.release_check._report import ReleaseCheckOut
from exactdocs.bootstrap.serving.release_check._routes import build_release_router
from exactdocs.bootstrap.serving.release_check._table import release_check_table
from exactdocs.bootstrap.serving.release_check._versions import newer

__all__ = [
    "ReleaseCheck",
    "ReleaseCheckConfiguredError",
    "ReleaseCheckIn",
    "ReleaseCheckOut",
    "build_release_router",
    "checking",
    "newer",
    "release_check_table",
]
