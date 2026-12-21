"""Ingestion sets a library's import settings, through the catalog."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.dtos import ChunkingIn as CatalogChunkingIn
from exactdocs.catalog.dtos import SetLibrarySettingsCommand, TagRuleIn
from exactdocs.catalog.ports.driving import SetLibrarySettings
from exactdocs.ingestion.models import ChunkingConfig, PathSelection, TagRule


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogLibrarySettings:
    """Implements ``ingestion.ports.driven.LibrarySettingsStore`` using the catalog."""

    set_library_settings: SetLibrarySettings
    """The catalog's storing of a library's import settings."""

    async def save(
        self,
        library: str,
        selection: PathSelection,
        tag_rules: Sequence[TagRule],
        chunking: ChunkingConfig,
    ) -> None:
        """Store the paths, tag rules and chunking on the library.

        Args:
            library: The library ID.
            selection: The paths to import.
            tag_rules: The tag rules.
            chunking: The chunking settings.
        """
        await self.set_library_settings(
            SetLibrarySettingsCommand(
                id=library,
                include_paths=list(selection.include),
                exclude_paths=list(selection.exclude),
                tag_rules=[TagRuleIn(pattern=r.pattern, tag=r.tag) for r in tag_rules],
                chunking=CatalogChunkingIn(
                    split_level=chunking.split_depth,
                    min_chars=chunking.min_chars,
                    max_chars=chunking.max_chars,
                    chunker=chunking.chunker,
                ),
            )
        )
