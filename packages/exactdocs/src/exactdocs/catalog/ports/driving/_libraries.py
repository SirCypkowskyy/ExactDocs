"""What other domains ask about a library: to add, describe, set up and remove it."""

from typing import Protocol

from exactdocs.catalog.dtos import (
    ApplyLogoCommand,
    ApplyReadmeCommand,
    CreateLibraryCommand,
    DiscardLibraryCommand,
    GetLibraryQuery,
    LibraryDetail,
    Removal,
    RemoveLibraryCommand,
    RemoveVersionCommand,
    SetLibrarySettingsCommand,
)


class CreateLibrary(Protocol):
    """Add a library without versions.

    Raises ``LibraryAlreadyExistsError`` or a validation error.
    """

    async def __call__(self, command: CreateLibraryCommand) -> LibraryDetail:
        """Run the use case.

        Args:
            command: The library's ID, source and settings.

        Returns:
            The new library, without versions.
        """
        ...


class DiscardLibrary(Protocol):
    """Remove a library that has no versions yet (the undo of ``CreateLibrary``).

    Does nothing for an unknown ID; raises ``LibraryNotEmptyError`` when it has versions.
    """

    async def __call__(self, command: DiscardLibraryCommand) -> None:
        """Run the use case.

        Args:
            command: The library.
        """
        ...


class RemoveVersion(Protocol):
    """Remove a version: it and its manifests are gone at once, in one transaction.

    Texts that no manifest uses any more are freed by ``CollectGarbage``. The default version is
    computed from the versions that remain, so it follows. Raises ``LibraryNotFoundError`` /
    ``VersionNotFoundError``; the ref must match exactly (a short SHA does not).
    """

    async def __call__(self, command: RemoveVersionCommand) -> Removal:
        """Run the use case.

        Args:
            command: The library and the exact ref.

        Returns:
            The manifests removed and the default version now.
        """
        ...


class ApplyReadme(Protocol):
    """Take title and description from the README of a just-imported version.

    Only the default version's README counts, and only for a field no user has edited. Raises
    ``LibraryNotFoundError``.
    """

    async def __call__(self, command: ApplyReadmeCommand) -> None:
        """Run the use case.

        Args:
            command: The version imported and what it says about the library.
        """
        ...


class ApplyLogo(Protocol):
    """Keep the logo a just-imported version has, or remove the library's when it has none.

    Only the default version's logo counts (#504). Raises ``LibraryNotFoundError``.
    """

    async def __call__(self, command: ApplyLogoCommand) -> None:
        """Run the use case.

        Args:
            command: The version imported and its logo, if any.
        """
        ...


class RemoveLibrary(Protocol):
    """Remove a library with all its versions and manifests, in one transaction.

    Raises ``LibraryNotFoundError``. Unlike ``DiscardLibrary`` it takes libraries that have
    versions.
    """

    async def __call__(self, command: RemoveLibraryCommand) -> Removal:
        """Run the use case.

        Args:
            command: The library.

        Returns:
            Every manifest removed.
        """
        ...


class SetLibrarySettings(Protocol):
    """Replace a library's paths and tag rules, and its chunking unless it is left out.

    Nothing is re-imported here: the importer re-processes the versions. Raises
    ``LibraryNotFoundError`` and a validation error for a tag rule that cannot be one.
    """

    async def __call__(self, command: SetLibrarySettingsCommand) -> LibraryDetail:
        """Run the use case.

        Args:
            command: The library and its new settings.

        Returns:
            The library as it is now.
        """
        ...


class IsLibraryIdTaken(Protocol):
    """Check creation ID availability without requiring read access to an existing library."""

    async def __call__(self, query: GetLibraryQuery) -> bool:
        """Check the catalog after verifying instance creation permission.

        Args:
            query: The proposed library ID.

        Returns:
            Whether a library already occupies the ID.
        """
        ...
