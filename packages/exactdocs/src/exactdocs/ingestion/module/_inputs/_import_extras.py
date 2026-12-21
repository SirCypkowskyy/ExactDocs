"""What an import keeps from a repository besides the articles: instruction files and a logo."""

from dataclasses import dataclass

from exactdocs.ingestion.ports.driven import GuidancePolicy, LibraryLogos, RepositoryFiles


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportExtras:
    """The adapters ``import_job`` keeps instruction files and logos with; without them, none."""

    files: RepositoryFiles | None = None
    """Reads the instruction files and the logo candidates; None: neither is kept."""
    guidance: GuidancePolicy | None = None
    """Which libraries keep their instruction files (RET-08); None: none do."""
    logos: LibraryLogos | None = None
    """Keeps the logo of a library's default version (#504); None: none is looked for."""
