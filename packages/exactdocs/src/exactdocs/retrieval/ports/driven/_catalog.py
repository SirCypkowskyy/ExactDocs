"""What retrieval reads from the catalog, in its own terms (the catalog answers).

Versions, libraries, active manifests, renames, article titles, suggested paths, a version's
articles and the instruction files kept with a manifest.
"""

from collections.abc import Collection, Mapping, Sequence
from typing import Protocol

from exactdocs.retrieval.models import (
    CatalogLibrary,
    DocTarget,
    InstructionFile,
    KnownVersions,
    ManifestPaths,
    ManifestStatus,
    SearchableVersion,
    ServedArticle,
    ServedArticles,
    TagFilter,
)


class SearchableVersions(Protocol):
    """Which version a search runs on, in retrieval's own terms (the catalog answers).

    Version is a hard filter: an unknown version is ``None``, never another version.
    """

    async def find(self, library: str, ref: str | None) -> SearchableVersion | None:
        """Return the exact ``ref`` (the default version when ``None``) and the manifest it serves.

        ``None`` when there is no such version or it has no active manifest.

        Args:
            library: The library ID, any letter case.
            ref: The exact ref; ``None`` for the default version.

        Returns:
            The version and its active manifest, or ``None``.
        """
        ...


class LibraryVersions(Protocol):
    """A library's imported versions, in retrieval's own terms (the catalog answers, #605)."""

    async def of(self, library: str) -> KnownVersions | None:
        """Return every imported ref of the library, newest first, and its default version.

        Args:
            library: The library ID, any letter case.

        Returns:
            The versions; ``None`` when the library is unknown (or hidden from the caller).
        """
        ...


class DefaultVersions(Protocol):
    """Every library's default version that has an active manifest, in one call."""

    async def all(self) -> Sequence[SearchableVersion]:
        """Return them sorted by library ID; libraries with nothing readable are left out.

        Returns:
            Each library's default version that can be searched.
        """
        ...


class Libraries(Protocol):
    """The libraries the catalog lists, in retrieval's own terms."""

    async def all(self) -> Sequence[CatalogLibrary]:
        """Return every library that has a default version; the rest cannot be queried.

        Returns:
            The libraries, in retrieval's terms.
        """
        ...

    async def canonical_id(self, library: str) -> str | None:
        """Spell the library's ID as the catalog does (IDs match in any letter case).

        Args:
            library: The ID as asked.

        Returns:
            The catalog's spelling; ``None`` when there is no such library, whether or not it
            has a version yet.
        """
        ...


class ActiveManifests(Protocol):
    """What the catalog says about manifests. Retrieval holds manifest IDs by value only.

    The order is: the catalog stores the manifest (pending), retrieval indexes it, the catalog
    activates it. So a manifest the catalog does not know is one it already dropped, or one
    whose Store call has not been answered yet; only an old one is safe to remove.
    """

    async def active_id(self, target: DocTarget) -> str | None:
        """Return the ID of the version's active manifest, or ``None`` when it has none.

        Args:
            target: The exact library version.

        Returns:
            The active manifest's ID, or ``None``.
        """
        ...

    async def statuses(self, manifest_ids: Collection[str]) -> Mapping[str, ManifestStatus]:
        """Return the status of each ID the catalog knows; unknown IDs are left out.

        A status this domain has no name for is ``ManifestStatus.OTHER``.

        Args:
            manifest_ids: The manifests to look up.

        Returns:
            The status of each known manifest, by ID.
        """
        ...


class RenamedPaths(Protocol):
    """Renames git saw, in retrieval's terms (the catalog answers)."""

    async def new_path(self, target: DocTarget, old_path: str) -> str | None:
        """Return where ``old_path`` of the version before is in the target version, or ``None``.

        ``None`` also when nothing is known (no map, no active manifest): never an error.

        Args:
            target: The version the path is looked up in.
            old_path: The article's path in the version before.

        Returns:
            The article's path now, or ``None``.
        """
        ...


class ArticleSuggestions(Protocol):
    """Paths of a version an agent may have meant by one it does not have (the catalog answers)."""

    async def close_to(self, target: DocTarget, path: str) -> Sequence[str]:
        """Return at most five paths of the target version close to ``path``, best first.

        Args:
            target: The exact library version.
            path: The path the version does not have.

        Returns:
            Close paths; empty when nothing is close or nothing is known (never an error).
        """
        ...


class ArticleTitles(Protocol):
    """The titles of a manifest's articles (the catalog answers, in one query)."""

    async def titles(self, articles: ManifestPaths) -> Mapping[str, str]:
        """Return the title of each of these articles of the manifest.

        Args:
            articles: The manifest and the article paths.

        Returns:
            The titles found; a path the manifest does not have (or a manifest collected
            meanwhile) is left out.
        """
        ...


class VersionArticles(Protocol):
    """The articles of one exact version, as the catalog stores them (the agentic explorer reads).

    Each answer names the manifest the catalog served it from, which is the version's active one
    at that moment: the explorer drops any answer from another manifest than the one searched (a
    re-sync activated a new one meanwhile), so it never reads another version's articles.
    """

    async def list(
        self, version: SearchableVersion, prefix: str, limit: int, tag_filter: TagFilter
    ) -> ServedArticles | None:
        """List the version's articles under a folder, by path, that the tag filter keeps.

        Args:
            version: The exact version.
            prefix: A folder (``guide``); empty for every article.
            limit: How many to return at most.
            tag_filter: The search's tag filter.

        Returns:
            At most ``limit`` articles and the manifest they come from; ``None`` when the folder
            is invalid or the version is gone.
        """
        ...

    async def read(self, version: SearchableVersion, path: str) -> ServedArticle | None:
        """Read one article's Markdown, verbatim.

        Args:
            version: The exact version.
            path: The article's path.

        Returns:
            Its text and the manifest it comes from, or ``None`` when the version has no such
            article.
        """
        ...


class InstructionFiles(Protocol):
    """The ``AGENTS.md`` / ``CLAUDE.md`` files kept with a manifest (RET-08), by its ID.

    Bootstrap implements it with the catalog, which stores them with the manifest the importer
    published: only the files of that one manifest, so a run never sees another version's.
    """

    async def of(self, manifest_id: str) -> Sequence[InstructionFile]:
        """Read the files kept with the manifest.

        Args:
            manifest_id: The searched version's manifest.

        Returns:
            Its files, sorted by path; none when it keeps none.
        """
        ...
