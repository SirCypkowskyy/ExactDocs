"""What the catalog needs for libraries: their store, their logos and who may use them."""

from collections.abc import Collection, Mapping, Sequence
from typing import Protocol

from exactdocs.catalog.models import (
    Access,
    Library,
    LibraryId,
    LibraryLogo,
    LibrarySettings,
    ManualTags,
    VersionRef,
)


class LibraryRepository(Protocol):
    """Persistence for catalog entries."""

    async def list_all(self) -> Sequence[Library]:
        """Return every library.

        Returns:
            The libraries with their versions.
        """
        ...

    async def get(self, library_id: LibraryId) -> Library | None:
        """Return the library with this ID, or ``None``.

        Args:
            library_id: The library ID.

        Returns:
            The library with its versions, or ``None``.
        """
        ...

    async def add(self, library: Library) -> None:
        """Store a new library (and its versions). Raises ``LibraryAlreadyExistsError``.

        The ID check and the write are one step, so two callers cannot both succeed.

        Args:
            library: The new library.
        """
        ...

    async def delete(self, library_id: LibraryId) -> None:
        """Remove the library and everything stored under it; nothing happens if it is absent.

        Args:
            library_id: The library.
        """
        ...

    async def save(self, library: Library) -> None:
        """Store the library, replacing any earlier entry with the same ID.

        The pin is left as stored (``pin_default`` owns it), so saving an older read keeps it.

        Args:
            library: The library, with its versions.
        """
        ...

    async def set_text(
        self, library_id: LibraryId, *, title: str | None, description: str | None
    ) -> None:
        """Set the given fields (not ``None``) and mark them as edited by a user.

        Touches nothing else, so it cannot undo a concurrent change. Absent IDs are ignored.

        Args:
            library_id: The library.
            title: The new title; ``None`` leaves it.
            description: The new description; ``None`` leaves it.
        """
        ...

    async def pin_default(self, library_id: LibraryId, ref: VersionRef | None) -> bool:
        """Pin the default version to ``ref``, or unpin with ``None``; touches nothing else.

        A ref is pinned only if the library has a version with exactly that ref, checked by the
        write itself, so a version removed in between is never pinned. Returns whether anything
        was written (``False``: no such library, or no such version).

        Args:
            library_id: The library.
            ref: The exact ref to pin; ``None`` unpins.

        Returns:
            Whether anything was written.
        """
        ...

    async def follow_readme(
        self, library_id: LibraryId, *, title: str, description: str, rules: Sequence[str]
    ) -> None:
        """Set title and description, except a field a user edited, and the rules, atomically.

        The edited flags are read by the write itself, so a user's edit that lands in between
        is never overwritten. Absent IDs are ignored. Rules are written only here (``add`` and
        ``save`` leave them alone), so a stale ``save`` cannot undo them.

        Args:
            library_id: The library.
            title: The title, unless a user edited it.
            description: The description, unless a user edited it.
            rules: The library's rules.
        """
        ...

    async def set_settings(self, library_id: LibraryId, settings: LibrarySettings) -> None:
        """Replace the library's settings; touches nothing else. Absent IDs are ignored.

        Args:
            library_id: The library.
            settings: The new settings.
        """
        ...

    async def get_manual_tags(self, library_id: LibraryId) -> Mapping[str, tuple[str, ...]]:
        """Return the library's manual tags by article path; empty for an unknown library.

        Args:
            library_id: The library.

        Returns:
            The manual tags, by the path they were set on.
        """
        ...

    async def set_manual_tags(self, library_id: LibraryId, tags: ManualTags) -> None:
        """Replace the manual tags of one path; no tags forgets the path. Absent IDs are ignored.

        They go when the library goes.

        Args:
            library_id: The library.
            tags: The path and its new tags.
        """
        ...


class LibraryLogos(Protocol):
    """Where each library's logo is kept (#504): one per library, gone with the library.

    ``LibraryRepository`` reads its ``digest`` into ``Library.logo``, so a repository and this
    store of one composition share their data.
    """

    async def get(self, library_id: LibraryId) -> LibraryLogo | None:
        """Return the library's logo.

        Args:
            library_id: The library.

        Returns:
            The logo; ``None`` when the library has none, or is not stored.
        """
        ...

    async def put(self, library_id: LibraryId, logo: LibraryLogo) -> None:
        """Make ``logo`` the library's logo, replacing any; nothing happens for an unknown library.

        Args:
            library_id: The library.
            logo: Its new logo.
        """
        ...

    async def remove(self, library_id: LibraryId) -> None:
        """Forget the library's logo, if it has one.

        Args:
            library_id: The library.
        """
        ...


class AccessPolicy(Protocol):
    """Library roles: what the caller may do with a library (a bridge to identity)."""

    async def can_create(self, library: str | None = None) -> bool:
        """Tell whether the caller has the instance-wide library creation permission.

        Args:
            library: Proposed ID when known; None before one is available.

        Returns:
            Whether creation is permitted.
        """
        ...

    async def allows(self, library: str, access: Access) -> bool:
        """Tell whether the caller may do what ``access`` stands for with the library.

        Args:
            library: The library ID (``/owner/repo``), any case.
            access: The role the action needs.

        Returns:
            ``True`` when the caller's effective role on the library is that or higher.
        """
        ...

    async def readable(self, libraries: Collection[str]) -> frozenset[str]:
        """Return the libraries the caller may read.

        Args:
            libraries: Library IDs.

        Returns:
            The lower-case IDs among them the caller may read.
        """
        ...

    async def claim(self, library: str) -> None:
        """Record the caller, if there is one, as the creator of a library just created.

        Args:
            library: The library ID.
        """
        ...

    async def forget(self, library: str) -> None:
        """Drop everything granted on a library that was removed.

        Args:
            library: The library ID.
        """
        ...
