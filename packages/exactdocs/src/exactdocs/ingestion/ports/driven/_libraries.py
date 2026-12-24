"""What ingestion asks of the catalog about libraries: IDs, settings, texts, tags, removal."""

from collections.abc import Sequence
from typing import Protocol

from exactdocs.ingestion.models import (
    ChunkingConfig,
    InstructionPolicy,
    KnownLibrary,
    NewLibrary,
    PathSelection,
    ProjectLogo,
    ProposedId,
    Removed,
    TaggedPath,
    TagRule,
)


class LibraryIds(Protocol):
    """What ingestion needs to know about the catalog, in its own words."""

    async def is_taken(self, library_id: ProposedId) -> bool:
        """Tell whether a library with this ``/owner/repo`` ID already exists.

        Args:
            library_id: The ID a new library would get.

        Returns:
            True when the catalog has a library with that ID, in any letter case.
        """
        ...


class NewLibraries(Protocol):
    """Where ingestion puts a library it was asked to add (the catalog, in its own words)."""

    async def add(self, library: NewLibrary) -> str:
        """Store the library and return its canonical ID.

        Raises a conflict when the ID is taken and a validation error when it is not a valid ID.

        Args:
            library: What to add.

        Returns:
            The library's ID as stored.
        """
        ...

    async def discard(self, library_id: str) -> None:
        """Remove a library that was just added and has no versions (the undo of ``add``).

        Args:
            library_id: The ID ``add`` returned.
        """
        ...


class KnownLibraries(Protocol):
    """Which libraries the instance has (the catalog, in ingestion's words)."""

    async def all(self) -> Sequence[KnownLibrary]:
        """Return every library, with versions or not.

        Returns:
            The libraries.
        """
        ...


class LibrarySettingsStore(Protocol):
    """Where a library's paths and tag rules are kept (the catalog, in ingestion's words)."""

    async def save(
        self,
        library: str,
        selection: PathSelection,
        tag_rules: Sequence[TagRule],
        chunking: ChunkingConfig,
    ) -> None:
        """Replace the library's paths, tag rules and chunking; raises if it is unknown.

        Imports read them when they run, so every import queued or running after this uses them.

        Args:
            library: The library ID.
            selection: The paths to import.
            tag_rules: Tags given to articles by path.
            chunking: How articles are cut into chunks.
        """
        ...


class LibraryTexts(Protocol):
    """Where a library's title and description are kept (the catalog, in ingestion's words)."""

    async def save(self, library: str, *, title: str | None, description: str | None) -> None:
        """Store a title and/or description the way an edit by hand is, so imports keep them.

        Raises ``NotFoundError`` for an unknown library. A ``None`` leaves that field as it is.

        Args:
            library: The library ID.
            title: The new title, cleaned; ``None``: unchanged.
            description: The new description, cleaned (empty: none); ``None``: unchanged.
        """
        ...


class GuidancePolicy(Protocol):
    """Whether a library keeps its instruction files (retrieval's repo guidance, RET-08)."""

    async def instruction_policy(self, library: str) -> InstructionPolicy:
        """Say whether imports of the library keep its ``AGENTS.md`` / ``CLAUDE.md`` files.

        Args:
            library: ``/owner/repo``, any letter case.

        Returns:
            ``KEEP`` when the library's repo guidance is on; ``DROP`` (the default) otherwise.
        """
        ...


class LibraryLogos(Protocol):
    """Where a library's logo is kept (the catalog, in ingestion's words, #504)."""

    async def wants_logo(self, library: str, ref: str) -> bool:
        """Tell whether a logo found in this version would be kept: it is the default version.

        An import asks before it looks for a logo, so only the default version's import reads
        the files. Raises ``NotFoundError`` for a library that is gone.

        Args:
            library: The library ID.
            ref: The activated version.

        Returns:
            True when the version is the library's default version now.
        """
        ...

    async def offer_logo(self, *, library: str, ref: str, logo: ProjectLogo | None) -> None:
        """Offer the logo an activated version has, or that it has none the importer can use.

        The catalog takes only the default version's (it checks again), and ``None`` then
        removes the library's logo: a logo never outlives the default version that had it.

        Args:
            library: The library ID.
            ref: The activated version.
            logo: The logo found, checked and cleaned; ``None`` when there is none.
        """
        ...


class Removals(Protocol):
    """Removes versions and libraries from the catalog (in ingestion's words)."""

    async def remove_version(self, library: str, ref: str) -> Removed:
        """Delete the version and its manifests at once; raises ``NotFoundError`` if unknown.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            The manifests deleted, for the chunk index.
        """
        ...

    async def remove_library(self, library: str) -> Removed:
        """Delete the library, its versions and manifests; raises ``NotFoundError`` if unknown.

        Args:
            library: The library ID.

        Returns:
            The manifests deleted, for the chunk index.
        """
        ...


class ManualTagStore(Protocol):
    """Where the tags users set by hand on an article path are kept (the catalog)."""

    async def set_tags(self, library: str, path: str, tags: Sequence[str]) -> TaggedPath:
        """Replace the path's manual tags for every version; re-tag the pending and active ones.

        Raises a not-found error for an unknown library and a validation error for a bad path or
        tag.

        Args:
            library: The library ID.
            path: The article's repository path.
            tags: The new manual tags; empty removes them.

        Returns:
            The path with its manual tags now.
        """
        ...
