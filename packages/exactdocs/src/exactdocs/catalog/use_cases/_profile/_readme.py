"""Follow the default version's README for the fields a user has not edited."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ApplyReadmeCommand
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import LibraryId, VersionRef
from exactdocs.catalog.ports.driven import LibraryRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplyReadmeUseCase:
    """Implements ``ports.driving.ApplyReadme``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""

    async def __call__(self, command: ApplyReadmeCommand) -> None:
        """Follow the default version's text for every field a user has not edited, and its rules.

        The text of any other version is ignored. No title means the repository name, no
        description means none, so a field never keeps text a version dropped; the same goes
        for the rules (there is no user edit of them).

        Only the two text columns and the rules are written, in one statement that keeps edited
        fields, so a concurrent user edit survives. The caller does not retry: if this fails the
        library keeps its old text and rules until the default version is imported again.

        Args:
            command: The version imported and what it says about the library.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        library = await self.repository.get(LibraryId(command.library))
        if library is None:
            raise LibraryNotFoundError(command.library)
        default = library.default_version()
        if default is None or default.ref != VersionRef(command.ref):
            return
        await self.repository.follow_readme(
            library.id,
            title=command.title or library.id.value.rsplit("/", 1)[-1],
            description=command.description or "",
            rules=tuple(command.rules),
        )
