"""Search one version and say how much of the chunks the text may carry."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import SearchDocsQuery, SearchDocsTextResult
from exactdocs.retrieval.kinds import Detail
from exactdocs.retrieval.use_cases._response_size import text_budget
from exactdocs.retrieval.use_cases._searching._docs import SearchDocsUseCase


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchDocsTextUseCase:
    """Implements ``ports.driving.SearchDocsText``."""

    search: SearchDocsUseCase
    """Runs the search."""
    token_budget: int | None = None
    """Size of the text, in estimated tokens, as for ``query-docs`` (a hard cap); ``None``:
    ``text_budget``'s, the best chunk whole up to ``WHOLE_FIRST_CHUNK_TOKEN_CAP``."""

    async def __call__(
        self, query: SearchDocsQuery, *, detail: Detail = Detail.CONCISE, caller: str | None = None
    ) -> SearchDocsTextResult:
        """Search, and say how much of the chunks the text may carry.

        Args:
            query: The search.
            detail: How much text the call asked for; an operator's budget overrides it.
            caller: The account searching; ``None`` for a stdio MCP process.

        Returns:
            The results, their chunks in the search's rank, and the text's budget.
        """
        found, ranked = await self.search.with_chunks(query, caller=caller)
        return SearchDocsTextResult(
            found=found,
            ranked=ranked,
            token_budget=self.token_budget
            or text_budget(detail, reranked=found.coverage.reranked > 0),
            whole_first=not self.token_budget,
        )
