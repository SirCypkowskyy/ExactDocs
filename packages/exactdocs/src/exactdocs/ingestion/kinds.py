"""The ingestion domain's closed value sets: what a job does, what a ref is, how git reaches it.

``JobState`` says where a job is in its life; ``errors`` reads it too, so it sits here.

``SlotState`` is what a server process finds of its executor slot (``ports.ExecutorSlots``).

``RefKind`` and ``VersionOrigin`` (who asked for a version) keep the module ``models`` gave them:
stored jobs and their OpenAPI keys name it there.
"""

from enum import StrEnum
from typing import Final


class JobKind(StrEnum):
    """What a job does. The job statistics list the kinds in this order."""

    # A job pickled before this enum holds its kind as plain text, which equals the member.
    IMPORT = "import"
    """Imports one version of a library."""
    REFRESH = "refresh"
    """Imports a version the catalog has; fails if it was removed meanwhile (no resurrection)."""
    REPROCESS = "reprocess"
    """Re-imports every version of a library at its commit after its paths changed (one job)."""
    RETAG = "retag"
    """Re-tags every version of a library from its stored articles after its tag rules changed."""
    RECHUNK = "rechunk"
    """Re-chunks (and re-tags) every version from its stored articles after its chunking changed."""
    COLLECT = "collect"
    """Frees what removed or replaced versions left on disk."""
    EMBED = "embed"
    """Embeds one version with the instance's embedding model, a durable step per batch (RET-01)."""
    PUSH = "push"
    """Syncs one pushed branch, or auto-imports after one pushed tag, when a forge's webhook said
    so."""


class JobState(StrEnum):
    """Where a job is in its life. Only ``queued`` and ``running`` jobs are unfinished."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    """A person cancelled it: before it started, or it stopped at its next step boundary."""


class SyncState(StrEnum):
    """How a library's content is kept up to date: its latest sync, or that nothing reads it."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NO_ACCESS = "no_access"
    """The latest sync succeeded, but the GitHub App it was read with is not connected any more."""


class RefKind(StrEnum):
    """What a requested ref turned out to be."""

    __module__ = "exactdocs.ingestion.models"  # stored jobs and the OpenAPI key name it there
    TAG = "tag"
    BRANCH = "branch"
    COMMIT = "commit"


class VersionOrigin(StrEnum):
    """Who asked for a version: a person (``manual``) or the scheduled check (``auto``).

    Retention (``AutoSync.keep_last``) only ever removes ``auto`` versions.
    """

    __module__ = "exactdocs.ingestion.models"  # stored jobs and the OpenAPI key name it there
    MANUAL = "manual"
    AUTO = "auto"


class GitHubAppOrigin(StrEnum):
    """Where the instance's GitHub App comes from, which says who can change it."""

    CONFIGURATION = "configuration"
    """The environment or the TOML file: only whoever runs the server."""
    WEB_UI = "web_ui"
    """An instance admin connected it in the web UI."""


class LostGitHubApp(StrEnum):
    """Why an app the instance has does not work any more."""

    DELETED = "deleted"
    """It was deleted on GitHub."""
    REFUSED = "refused"
    """GitHub does not accept its key."""
    UNREADABLE = "unreadable"
    """The instance's secret key has changed, so its key does not open."""


class GitHubAppProblem(StrEnum):
    """Why an app's details are refused. Fixed texts: none of them can repeat the key."""

    ADDRESS = "the GitHub address is https:// and a host name, such as https://github.com"
    """Another scheme, or more than a host."""
    KEY = "the private key is not an RSA key in PEM form (the .pem file GitHub generates)"
    """It does not sign."""
    NOT_GITHUB = "no GitHub API answers at that address, or it has no app with this client ID"
    """Nothing there knows the app."""
    RETURN_URL = "the address to return to is not a web address of this instance"
    """GitHub would send the browser elsewhere."""


class AppStanding(StrEnum):
    """Where a GitHub App stands with one repository."""

    INSTALLED = "installed"
    """It reads the repository."""
    SUSPENDED = "suspended"
    """It is installed there, and someone paused it: GitHub gives it no token."""
    ABSENT = "absent"
    """It is not installed there."""


class GitTransport(StrEnum):
    """How git reaches a repository: the schemes ``RepositoryUrl.parse`` accepts."""

    HTTPS = "https"
    """``https://host/path``."""
    HTTP = "http"
    """``http://host/path``, unencrypted."""
    SSH = "ssh"
    """Also ``user@host:path``."""
    FILE = "file"
    """``file:///path``, a repository on the server's own disk."""


class CredentialKind(StrEnum):
    """What a library's private repository is read with; the ``kind`` of a credential sent."""

    TOKEN = "token"  # ruff: ignore[hardcoded-password-string] (a name)
    """An access token, over https."""
    SSH_KEY = "ssh_key"
    """A deploy key, over ssh."""
    GITHUB_APP = "github_app"
    """The instance's GitHub App; the library stores no secret."""


class SlotState(StrEnum):
    """What ``ExecutorSlots.keep`` found."""

    HELD = "held"
    """This process still holds its slot."""
    RETAKEN = "retaken"
    """The slot was lost (its connection died) and this process holds it again."""
    LOST = "lost"
    """Another process holds the slot now."""
    UNKNOWN = "unknown"
    """The database cannot be reached to tell (an outage, a failover in progress)."""


IMPORT_KINDS: Final[frozenset[JobKind]] = frozenset({JobKind.IMPORT, JobKind.REFRESH})
"""Kinds of job that import; removal waits for them and the sync state counts them."""
LIBRARY_KINDS: Final[frozenset[JobKind]] = frozenset(
    {JobKind.REPROCESS, JobKind.RECHUNK, JobKind.RETAG}
)
"""Kinds of job that touch every version of the library (their ``version`` is ``None``)."""
EMBED_AFTER_KINDS: Final[frozenset[JobKind]] = frozenset(
    {JobKind.IMPORT, JobKind.REFRESH, JobKind.REPROCESS, JobKind.RECHUNK}
)
"""Kinds of job whose new chunks need embedding: each queues ``embed`` jobs when it succeeds."""
CHANGE_JOBS: Final[dict[str, JobKind]] = {
    "paths": JobKind.REPROCESS,
    "chunking": JobKind.RECHUNK,
    "tags": JobKind.RETAG,
}
"""The job that applies each kind of settings change (keyed by ``SettingsChange`` value)."""
JOB_KINDS: Final[tuple[JobKind, ...]] = tuple(JobKind)
"""Every kind of job, in the order the job statistics list them (each day counts every one)."""
