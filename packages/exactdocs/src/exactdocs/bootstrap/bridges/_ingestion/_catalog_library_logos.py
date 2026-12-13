"""Ingestion applies a repository's logo, through the catalog."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ApplyLogoCommand, GetLibraryQuery, LogoIn
from exactdocs.catalog.ports.driving import ApplyLogo, GetLibrary
from exactdocs.ingestion.models import ProjectLogo


@dataclass(frozen=True, slots=True, kw_only=True)
class CatalogLibraryLogos:
    """Implements ``ingestion.ports.driven.LibraryLogos`` using the catalog (#504)."""

    get_library: GetLibrary
    """The catalog's library read: which version is the default."""
    apply_logo: ApplyLogo
    """The catalog's update of a library's logo from a version."""

    async def wants_logo(self, library: str, ref: str) -> bool:
        """Tell whether the version is the library's default now.

        Args:
            library: The library ID.
            ref: The activated version.

        Returns:
            True for the default version.
        """
        detail = await self.get_library(GetLibraryQuery(id=library))
        return detail.default_version == ref

    async def offer_logo(self, *, library: str, ref: str, logo: ProjectLogo | None) -> None:
        """Offer the version's logo to the catalog, which keeps only the default version's.

        Args:
            library: The library ID.
            ref: The activated version.
            logo: The logo found, or ``None`` when there is none.
        """
        found = None
        if logo is not None:
            found = LogoIn.model_validate(
                {"path": logo.path, "content_type": logo.content_type, "data": logo.data}
            )
        await self.apply_logo(ApplyLogoCommand(library=library, ref=ref, logo=found))
