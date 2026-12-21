"""Search tracing: the tracer and the span it hands back."""

from contextlib import AbstractContextManager
from typing import Protocol


class SearchSpan(Protocol):
    """An open search span: it can still learn which mode really answered."""

    def answered_by(self, mode: str) -> None:
        """Record the mode that answered, when a pipeline fell back to a cheaper one.

        Args:
            mode: The mode in the result (``retrieval.mode``).
        """
        ...


class SearchTracer(Protocol):
    """Marks a search and its stages for whoever observes them (traces and metrics, OPS-01).

    The use cases open a span per search and one per stage inside it. The query text is handed
    over separately: an adapter records it only when the operator explicitly opted in.
    """

    def span(
        self, name: str, *, mode: str, query: str | None = None, **attributes: str | None
    ) -> AbstractContextManager[SearchSpan]:
        """Open the span ``name`` (``search_docs``, ``search_docs.rank``...) until the block ends.

        Args:
            name: The search, or the search and its stage after a dot.
            mode: The retrieval mode the search was chosen to run in (``bm25``); the block may
                replace it with the mode that answered (``SearchSpan.answered_by``).
            query: The query text, recorded only when the adapter was told to.
            attributes: Further labels (library, ref); ``None`` ones are left out.

        Returns:
            A context manager: the span lasts as long as its block.
        """
        ...

    def fallback(self, *, mode: str, reason: str) -> None:
        """Count a search answered by a cheaper mode (``exactdocs.ai.fallbacks``).

        Args:
            mode: The mode that answered.
            reason: Why it did (a ``FallbackReason`` value).
        """
        ...

    def cache_hit(self, *, cache: str, mode: str) -> None:
        """Count a search whose LLM step a cache answered (``exactdocs.ai.cache_hits``).

        Args:
            cache: Which cache (``agentic_answer``, ``hyde_answer``).
            mode: The mode that answered.
        """
        ...
