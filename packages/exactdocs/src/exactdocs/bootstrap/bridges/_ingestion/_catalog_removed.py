"""The catalog's removal in ingestion's terms."""

from exactdocs.catalog.dtos import Removal as CatalogRemoval
from exactdocs.ingestion.models import Removed


def removal(result: CatalogRemoval) -> Removed:
    """Translate the catalog's removal into ingestion's.

    Args:
        result: What the catalog removed.

    Returns:
        The same, in ingestion's terms.
    """
    return Removed(
        library=result.library,
        ref=result.ref,
        manifest_ids=tuple(result.manifest_ids),
        default_ref=result.default_ref,
    )
