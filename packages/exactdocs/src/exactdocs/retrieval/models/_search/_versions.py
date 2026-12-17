"""The exact library version a search runs on, and links into its sources."""

from dataclasses import dataclass
from enum import StrEnum

from exactdocs_kernel import section_link


@dataclass(frozen=True, slots=True, kw_only=True)
class DocTarget:
    """The exact library version a search is pinned to. Version is a hard filter."""

    library: str
    """The library ID, `/owner/repo`."""
    version: str
    """The exact ref."""


class SourceHost(StrEnum):
    """Where the documented repository is hosted; ``git`` is any other server."""

    GITHUB = "github"
    GITLAB = "gitlab"
    BITBUCKET = "bitbucket"
    GITEA = "gitea"
    GIT = "git"


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchableVersion:
    """A library version a search may run on: exactly this version's active manifest."""

    library: str
    """The library ID as the catalog spells it."""
    version: str
    """The exact ref."""
    manifest_id: str
    """The version's active manifest, the only one a search reads."""
    commit_sha: str
    """The commit the version was imported at."""
    repository_url: str
    """The repository's URL, for source links."""
    host: SourceHost
    """The repository's host, which decides how a source link is built."""
    rules: tuple[str, ...] = ()
    """The library's ``context7.json`` rules (LIB-06), untrusted repository text."""


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownVersions:
    """A library's imported versions as the catalog lists them, active manifest or not (#605).

    A search reads a ref that names no version as the one of these it names but for a leading
    ``v``; failing that, its error names them.
    """

    versions: tuple[str, ...]
    """Every imported ref, the most recently imported first."""
    default: str | None
    """The default version's ref; ``None`` while nothing is imported."""


def source_link(version: SearchableVersion, article_path: str, anchor: str) -> str | None:
    """Link to the section at the version's commit, or ``None`` for hosts we cannot build one for.

    Pinned to the commit SHA, so the link keeps showing the text the search returned.

    Args:
        version: The version.
        article_path: The article's path.
        anchor: The section's anchor; empty for the article itself.

    Returns:
        The link, or ``None``.
    """
    return section_link(
        version.host.value, version.repository_url, version.commit_sha, article_path, anchor
    )
