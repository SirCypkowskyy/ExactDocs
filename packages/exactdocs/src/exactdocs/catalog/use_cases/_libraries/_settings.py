"""Replace a library's paths, tag rules and chunking."""

from dataclasses import dataclass, replace

from exactdocs.catalog.dtos import LibraryDetail, SetLibrarySettingsCommand
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import Access, ChunkingConfig, LibraryId, TagRule
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository
from exactdocs.catalog.use_cases._lookups import require


@dataclass(frozen=True, slots=True, kw_only=True)
class SetLibrarySettingsUseCase:
    """Implements ``ports.driving.SetLibrarySettings``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: SetLibrarySettingsCommand) -> LibraryDetail:
        """Replace paths and tag rules; the chunking too unless it is left out.

        Args:
            command: The library and its new settings.

        Returns:
            The library as it is now.

        Raises:
            LibraryNotFoundError: The library is not in the catalog, or was removed meanwhile.
        """
        await require(self.access, command.id, Access.ADMINISTER)
        library = await self.repository.get(LibraryId(command.id))
        if library is None:
            raise LibraryNotFoundError(command.id)
        wanted = command.chunking
        settings = replace(
            library.settings,
            include_paths=tuple(command.include_paths),
            exclude_paths=tuple(command.exclude_paths),
            tag_rules=tuple(TagRule(pattern=r.pattern, tag=r.tag) for r in command.tag_rules),
            chunking=library.settings.chunking
            if wanted is None
            else ChunkingConfig(
                split_level=wanted.split_level,
                min_chars=wanted.min_chars,
                max_chars=wanted.max_chars,
                chunker=wanted.chunker,
            ),
        )
        await self.repository.set_settings(library.id, settings)
        updated = await self.repository.get(library.id)
        if updated is None:  # deleted in between
            raise LibraryNotFoundError(command.id)
        return LibraryDetail.from_model(updated)
