"""Drop the chunks of what a removal took away."""

import logging

from exactdocs.ingestion.models import Removed
from exactdocs.ingestion.ports.driven import ChunkIndex

log = logging.getLogger(__name__)


async def forget_chunks(index: ChunkIndex, removed: Removed) -> None:
    """Drop the removed manifests' chunks now; if it fails the collection job sweeps them.

    Args:
        index: Where the chunks are.
        removed: What the catalog removed.
    """
    try:
        await index.remove(removed.manifest_ids)
    except Exception:
        log.exception("could not remove the chunks of %s", removed.library)
