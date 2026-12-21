"""The account a search runs for, as one fixed account (tests)."""

from dataclasses import dataclass

from exactdocs.retrieval.models import Searcher


@dataclass(frozen=True, slots=True, kw_only=True)
class StaticSearchers:
    """Implements ``ports.driven.Searchers`` with one fixed account (tests)."""

    searcher: Searcher | None = None
    """Who every request is from; ``None``: nobody."""

    async def current(self) -> Searcher | None:
        """Describe the account of the current request.

        Returns:
            The fixed one.
        """
        return self.searcher
