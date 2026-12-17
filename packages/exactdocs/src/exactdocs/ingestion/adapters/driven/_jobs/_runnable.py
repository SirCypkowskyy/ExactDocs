"""Jobs of the kinds this release knows. A newer release sharing the database may store others."""

import logging
from collections.abc import Iterable

from exactdocs.ingestion.adapters.driven._jobs._kinded import Kinded
from exactdocs.ingestion.kinds import JobKind

log = logging.getLogger(__name__)


def runnable[T: Kinded](
    items: Iterable[T], previous: set[tuple[str, str]] | None = None
) -> list[T]:
    """Keep the jobs of the kinds this release knows; the release that stored the others runs them.

    Args:
        items: Jobs, or rows of the jobs table.
        previous: For polling, the unknown IDs and kinds from the last read. Updated in place.

    Returns:
        Those of a known kind, in their order. One warning counts the others.
    """
    kept: list[T] = []
    skipped = set()
    for item in items:
        if item.kind in JobKind:
            kept.append(item)
        else:
            skipped.add((item.id, item.kind))
    if skipped == previous:
        return kept
    if previous is not None:
        previous.clear()
        previous.update(skipped)
    if skipped:
        log.warning("left out %d job(s) of a kind this release does not know", len(skipped))
    return kept
