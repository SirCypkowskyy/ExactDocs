"""``InMemoryLibraryRepository``: the libraries with their versions, settings and manual tags."""

from collections.abc import Iterable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Self

from exactdocs.catalog.errors import LibraryAlreadyExistsError
from exactdocs.catalog.models import (
    Library,
    LibraryId,
    LibraryLogo,
    LibrarySettings,
    ManualTags,
    VersionRef,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryLibraryRepository:
    """Implements ``ports.driven.LibraryRepository``. For tests."""

    libraries: MutableMapping[LibraryId, Library] = field(default_factory=dict)
    """The libraries, by ID."""
    manual_tags: dict[LibraryId, dict[str, tuple[str, ...]]] = field(default_factory=dict)
    """Each library's manual tags, by the path they were set on."""
    logos: dict[LibraryId, LibraryLogo] = field(default_factory=dict)
    """Each library's logo (``InMemoryLibraryLogos`` writes them; reads give their digest)."""

    @classmethod
    def of(cls, libraries: Iterable[Library]) -> Self:
        """Create a repository pre-filled with ``libraries``.

        Args:
            libraries: The libraries.

        Returns:
            The repository.
        """
        return cls(libraries={lib.id: lib for lib in libraries})

    async def list_all(self) -> Sequence[Library]:
        """Return every library.

        Returns:
            The libraries with their versions.
        """
        return tuple(self._shown(library) for library in self.libraries.values())

    async def get(self, library_id: LibraryId) -> Library | None:
        """Return the library with this ID, or ``None``.

        Args:
            library_id: The library ID.

        Returns:
            The library with its versions, or ``None``.
        """
        library = self.libraries.get(library_id)
        return None if library is None else self._shown(library)

    def _shown(self, library: Library) -> Library:
        """Give a stored library the digest of its logo now, as the SQL adapter's join does.

        Args:
            library: The library as stored.

        Returns:
            The library with ``logo`` set from ``logos``.
        """
        logo = self.logos.get(library.id)
        return replace(library, logo=None if logo is None else logo.digest)

    async def add(self, library: Library) -> None:
        """Store a new library; raises ``LibraryAlreadyExistsError`` if the ID is taken.

        Args:
            library: The new library.

        Raises:
            LibraryAlreadyExistsError: The library ID is taken.
        """
        if library.id in self.libraries:
            raise LibraryAlreadyExistsError(library.id.value)
        # pinned and given rules only later
        self.libraries[library.id] = replace(library, pinned_version=None, rules=())

    async def delete(self, library_id: LibraryId) -> None:
        """Remove the library, if present.

        Args:
            library_id: The library.
        """
        self.libraries.pop(library_id, None)
        self.manual_tags.pop(library_id, None)
        self.logos.pop(library_id, None)

    async def get_manual_tags(self, library_id: LibraryId) -> Mapping[str, tuple[str, ...]]:
        """Return the library's manual tags by path.

        Args:
            library_id: The library.

        Returns:
            The manual tags, by the path they were set on.
        """
        return dict(self.manual_tags.get(library_id, {}))

    async def set_manual_tags(self, library_id: LibraryId, tags: ManualTags) -> None:
        """Replace one path's manual tags; none forgets the path.

        Args:
            library_id: The library.
            tags: The path and its new tags.
        """
        if library_id not in self.libraries:
            return
        by_path = self.manual_tags.setdefault(library_id, {})
        if tags.tags:
            by_path[tags.path] = tags.tags
        else:
            by_path.pop(tags.path, None)

    async def save(self, library: Library) -> None:
        """Store the library; versions it already has are kept as they are, new ones are added.

        Args:
            library: The library, with its versions.
        """
        stored = self.libraries.get(library.id)
        known = {v.ref: v for v in stored.versions} if stored else {}
        merged = known | {v.ref: v for v in library.versions if v.ref not in known}
        self.libraries[library.id] = replace(
            library,
            versions=frozenset(merged.values()),
            pinned_version=stored.pinned_version if stored else None,
            rules=stored.rules if stored else (),
        )

    async def set_settings(self, library_id: LibraryId, settings: LibrarySettings) -> None:
        """Replace the library's settings.

        Args:
            library_id: The library.
            settings: The new settings.
        """
        if (stored := self.libraries.get(library_id)) is not None:
            self.libraries[library_id] = replace(stored, settings=settings)

    async def set_text(
        self, library_id: LibraryId, *, title: str | None, description: str | None
    ) -> None:
        """Set the given fields and mark them as edited.

        Args:
            library_id: The library.
            title: The new title; ``None`` leaves it.
            description: The new description; ``None`` leaves it.
        """
        if (stored := self.libraries.get(library_id)) is None:
            return
        changes: dict[str, str | bool] = {}
        if title is not None:
            changes |= {"title": title, "title_edited": True}
        if description is not None:
            changes |= {"description": description, "description_edited": True}
        self.libraries[library_id] = replace(stored, **changes)

    async def pin_default(self, library_id: LibraryId, ref: VersionRef | None) -> bool:
        """Pin ``ref`` if the library has that version; ``None`` unpins.

        Args:
            library_id: The library.
            ref: The exact ref to pin; ``None`` unpins.

        Returns:
            Whether anything was written.
        """
        stored = self.libraries.get(library_id)
        if stored is None or (ref is not None and all(v.ref != ref for v in stored.versions)):
            return False
        self.libraries[library_id] = replace(stored, pinned_version=ref)
        return True

    async def follow_readme(
        self, library_id: LibraryId, *, title: str, description: str, rules: Sequence[str]
    ) -> None:
        """Set the fields no user edited, and the rules.

        Args:
            library_id: The library.
            title: The title, unless a user edited it.
            description: The description, unless a user edited it.
            rules: The library's rules.
        """
        if (stored := self.libraries.get(library_id)) is None:
            return
        self.libraries[library_id] = replace(
            stored,
            title=stored.title if stored.title_edited else title,
            description=stored.description if stored.description_edited else description,
            rules=tuple(rules),
        )
