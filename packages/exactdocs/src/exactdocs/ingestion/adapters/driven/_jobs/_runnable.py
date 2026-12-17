"""Jobs of the kinds this release knows. A newer release sharing the database may store others."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass, field

from exactdocs.ingestion.adapters.driven._jobs._kinded import Kinded
from exactdocs.ingestion.kinds import JobKind

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunnableJobs:
    """Filter stored jobs and report each unknown ID once across all reads of this store."""

    _reported: set[str] = field(default_factory=set, init=False, compare=False, repr=False)
    """IDs already reported, including jobs absent from a later page or queue poll."""

    def keep[T: Kinded](self, items: Iterable[T]) -> list[T]:
        """Keep known jobs in order and warn about newly encountered unknown jobs.

        Args:
            items: Jobs, or rows of the jobs table.

        Returns:
            Jobs of a known kind, in their original order.
        """
        kept: list[T] = []
        unseen: list[tuple[str, str]] = []
        for item in items:
            if item.kind in JobKind:
                kept.append(item)
            elif item.id not in self._reported:
                self._reported.add(item.id)
                unseen.append((item.kind, item.id))
        if unseen:
            examples = ", ".join(f"{key!r} ({kind!r})" for kind, key in sorted(unseen)[:5])
            log.warning("left out %d job(s) of unknown kind: %s", len(unseen), examples)
        return kept
