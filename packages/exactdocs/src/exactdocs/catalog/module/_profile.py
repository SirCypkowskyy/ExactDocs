"""``ProfilePorts``: the use cases that keep a library's README text and logo."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.module._stand_ins import NoLogos
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryLogos, LibraryRepository
from exactdocs.catalog.ports.driving import ApplyLogo, ApplyReadme, GetLogo
from exactdocs.catalog.use_cases import ApplyLogoUseCase, ApplyReadmeUseCase, GetLogoUseCase


@dataclass(frozen=True, slots=True, kw_only=True)
class ProfilePorts:
    """A library's profile, the ports of ``CatalogModule`` with the same names."""

    apply_readme: ApplyReadme
    """Take title and description from the README of a just-imported version."""
    apply_logo: ApplyLogo
    """Keep the logo of a just-imported default version, or remove the library's (#504)."""
    get_logo: GetLogo
    """Read a library's logo (#504)."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        access: AccessPolicy,
        logos: LibraryLogos | None,
    ) -> Self:
        """Build the profile use cases.

        Args:
            repository: Stores the libraries.
            access: Library roles: what the caller may do with a library.
            logos: Keeps each library's logo; without it no library has one.

        Returns:
            The profile use cases.
        """
        return cls(
            apply_readme=ApplyReadmeUseCase(repository=repository),
            apply_logo=ApplyLogoUseCase(repository=repository, logos=logos or NoLogos()),
            get_logo=GetLogoUseCase(repository=repository, logos=logos or NoLogos(), access=access),
        )
