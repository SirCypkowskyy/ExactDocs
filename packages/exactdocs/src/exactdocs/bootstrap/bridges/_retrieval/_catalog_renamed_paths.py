"""Retrieval follows a renamed article path, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ResolveRenamedPathQuery
from exactdocs.catalog.ports.driving import ResolveRenamedPath
from exactdocs.retrieval.models import DocTarget
from exactdocs_kernel import NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogRenamedPaths:
    """Implements ``retrieval.ports.driven.RenamedPaths`` using the catalog."""

    resolve_renamed_path: ResolveRenamedPath
    """The catalog's lookup of a path in the active manifest's rename map."""

    async def new_path(self, target: DocTarget, old_path: str) -> str | None:
        """Follow the rename map of the active manifest; ``None`` when nothing is known.

        Args:
            target: The library version.
            old_path: The path that may have moved.

        Returns:
            The article's new path, or ``None``.
        """
        try:
            found = await self.resolve_renamed_path(
                ResolveRenamedPathQuery(library=target.library, ref=target.version, path=old_path)
            )
        except NotFoundError:
            return None
        return None if found is None else found.new_path
