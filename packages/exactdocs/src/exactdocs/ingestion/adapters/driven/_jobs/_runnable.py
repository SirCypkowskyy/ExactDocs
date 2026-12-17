"""Jobs of the kinds this release knows. A newer release sharing the database may store others."""

import logging
from collections.abc import Iterable

from exactdocs.ingestion.adapters.driven._jobs._kinded import Kinded
from exactdocs.ingestion.kinds import JobKind

log = logging.getLogger(__name__)


def runnable[T: Kinded](items: Iterable[T]) -> list[T]:
    """Keep the jobs of the kinds this release knows; the release that stored the others runs them.

    Args:
        items: Jobs, or rows of the jobs table.

    Returns:
        Those of a known kind, in their order. One warning counts the others.
    """
    items = list(items)
    kept = [item for item in items if item.kind in JobKind]
    if skipped := len(items) - len(kept):
        log.warning("left out %d job(s) of a kind this release does not know", skipped)
    return kept
