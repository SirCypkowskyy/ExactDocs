"""The catalog's record of where an article's imported tags came from."""

from exactdocs.catalog.dtos import TagSourcesIn
from exactdocs.ingestion.models import ImportedTags


def tag_sources(imported: ImportedTags) -> TagSourcesIn:
    """Map ingestion's imported tags to the catalog's record of their sources.

    Args:
        imported: An article's imported tags and their sources.

    Returns:
        The catalog's DTO.
    """
    return TagSourcesIn(front_matter=list(imported.front_matter), rules=list(imported.rules))
