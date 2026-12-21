"""Store a new library without versions."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import CreateLibraryCommand, LibraryDetail
from exactdocs.catalog.errors import LibraryCreationDeniedError
from exactdocs.catalog.models import (
    ChunkingConfig,
    HostKind,
    Library,
    LibraryId,
    LibrarySettings,
    TagRule,
    VersionRef,
)
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateLibraryUseCase:
    """Implements ``ports.driving.CreateLibrary``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: CreateLibraryCommand) -> LibraryDetail:
        """Store a new library without versions; the repository refuses a taken ID.

        Args:
            command: The library's ID, source and settings.

        Returns:
            The new library, without versions.

        Raises:
            LibraryCreationDeniedError: The caller lacks instance creation permission.
        """
        if not await self.access.can_create(command.id):
            raise LibraryCreationDeniedError
        library = Library(
            id=LibraryId(command.id),
            title=command.title,
            source_url=command.source_url,
            host=HostKind(command.host),
            default_branch=VersionRef(command.default_branch) if command.default_branch else None,
            settings=LibrarySettings(
                include_paths=tuple(command.include_paths),
                exclude_paths=tuple(command.exclude_paths),
                tag_rules=tuple(TagRule(pattern=r.pattern, tag=r.tag) for r in command.tag_rules),
                chunking=ChunkingConfig()
                if (wanted := command.chunking) is None
                else ChunkingConfig(
                    split_level=wanted.split_level,
                    min_chars=wanted.min_chars,
                    max_chars=wanted.max_chars,
                    chunker=wanted.chunker,
                ),
            ),
        )
        await self.repository.add(library)
        await self.access.claim(library.id.value)
        return LibraryDetail.from_model(library)
