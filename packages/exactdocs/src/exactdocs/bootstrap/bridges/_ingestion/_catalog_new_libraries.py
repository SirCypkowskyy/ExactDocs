"""Ingestion creates and discards libraries, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ChunkingIn as CatalogChunkingIn
from exactdocs.catalog.dtos import CreateLibraryCommand, DiscardLibraryCommand, HostKind, TagRuleIn
from exactdocs.catalog.ports.driving import CreateLibrary, DiscardLibrary
from exactdocs.ingestion.models import NewLibrary


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogNewLibraries:
    """Implements ``ingestion.ports.driven.NewLibraries`` using the catalog."""

    create_library: CreateLibrary
    """The catalog's creation of a library."""
    discard_library: DiscardLibrary
    """The catalog's removal of a library whose first import failed."""

    async def add(self, library: NewLibrary) -> str:
        """Create the library in the catalog; return its canonical ID.

        Args:
            library: The library to create.

        Returns:
            The ID as the catalog spells it.
        """
        created = await self.create_library(
            CreateLibraryCommand(
                id=library.library_id,
                title=library.title,
                source_url=library.source_url,
                host=HostKind(library.host.value),
                default_branch=library.default_branch,
                include_paths=list(library.selection.include),
                exclude_paths=list(library.selection.exclude),
                tag_rules=[TagRuleIn(pattern=r.pattern, tag=r.tag) for r in library.tag_rules],
                chunking=None
                if (config := library.chunking) is None
                else CatalogChunkingIn(
                    split_level=config.split_depth,
                    min_chars=config.min_chars,
                    max_chars=config.max_chars,
                    chunker=config.chunker,
                ),
            )
        )
        return created.id

    async def discard(self, library_id: str) -> None:
        """Remove the library from the catalog again.

        Args:
            library_id: The library ID.
        """
        await self.discard_library(DiscardLibraryCommand(id=library_id))
