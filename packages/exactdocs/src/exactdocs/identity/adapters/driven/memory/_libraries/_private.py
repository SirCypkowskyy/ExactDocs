"""Which libraries are private."""

from collections.abc import Collection
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryPrivateLibraries:
    """Implements ``ports.driven.PrivateLibraries``. For tests."""

    private: set[str] = field(default_factory=set)
    """The private libraries, lower-case."""

    async def set_private(self, library: str, *, private: bool) -> None:
        """Note whether a library is private.

        Args:
            library: The library ID, lower-case.
            private: Whether it is.
        """
        if private:
            self.private.add(library)
        else:
            self.private.discard(library)

    async def private_among(self, libraries: Collection[str]) -> frozenset[str]:
        """Return the private libraries among these.

        Args:
            libraries: Library IDs, lower-case.

        Returns:
            The private ones.
        """
        return frozenset(self.private.intersection(libraries))
