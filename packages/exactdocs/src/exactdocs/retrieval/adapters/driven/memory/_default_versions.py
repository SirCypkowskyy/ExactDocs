"""The default versions of the catalog, as a fixed list (tests)."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.models import SearchableVersion


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryDefaultVersions:
    """Implements ``ports.driven.DefaultVersions`` with a fixed list."""

    versions: Sequence[SearchableVersion] = ()
    """The default versions, in any order."""

    async def all(self) -> Sequence[SearchableVersion]:
        """Return the versions sorted by library.

        Returns:
            The versions, sorted by library ID.
        """
        return sorted(self.versions, key=lambda v: v.library)
