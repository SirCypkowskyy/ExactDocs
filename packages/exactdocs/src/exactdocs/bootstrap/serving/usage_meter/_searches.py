"""The ports that search, counted as searches."""

from dataclasses import dataclass

from exactdocs.bootstrap.serving.usage_meter._meter import Meter
from exactdocs.retrieval.dtos import (
    QueryDocsQuery,
    QueryDocsResult,
    SearchAllQuery,
    SearchAllResult,
    SearchDocsQuery,
    SearchDocsResult,
    SearchDocsTextResult,
)
from exactdocs.retrieval.kinds import Detail
from exactdocs.retrieval.ports.driving import (
    QueryDocs,
    SearchAllLibraries,
    SearchDocs,
    SearchDocsText,
)
from exactdocs.usage.models import Operation


@dataclass(frozen=True, slots=True, kw_only=True)
class MeteredSearchDocs:
    """Retrieval's ``SearchDocs``, each search of one library counted to it."""

    search_docs: SearchDocs
    """Retrieval's use case."""
    meter: Meter
    """Counts the search."""

    async def __call__(
        self, query: SearchDocsQuery, *, caller: str | None = None
    ) -> SearchDocsResult:
        """Search, then count it.

        Args:
            query: The search.
            caller: The account searching (its spend and rate limit).

        Returns:
            The results.
        """
        result = await self.search_docs(query, caller=caller)
        await self.meter.count(Operation.SEARCH, [result.library])
        return result


@dataclass(frozen=True, slots=True, kw_only=True)
class MeteredSearchDocsText:
    """Retrieval's ``SearchDocsText``, each search of one library counted to it."""

    search_docs_text: SearchDocsText
    """Retrieval's use case."""
    meter: Meter
    """Counts the search."""

    async def __call__(
        self, query: SearchDocsQuery, *, detail: Detail = Detail.CONCISE, caller: str | None = None
    ) -> SearchDocsTextResult:
        """Search, then count it.

        Args:
            query: The search.
            detail: How much text the call asked for.
            caller: The account searching (its spend and rate limit).

        Returns:
            The results with their chunks.
        """
        searched = await self.search_docs_text(query, detail=detail, caller=caller)
        await self.meter.count(Operation.SEARCH, [searched.found.library])
        return searched


@dataclass(frozen=True, slots=True, kw_only=True)
class MeteredSearchAll:
    """Retrieval's ``SearchAllLibraries``: a search of several libraries counts to none."""

    search_all_libraries: SearchAllLibraries
    """Retrieval's use case."""
    meter: Meter
    """Counts the search."""

    async def __call__(
        self, query: SearchAllQuery, *, caller: str | None = None
    ) -> SearchAllResult:
        """Search, then count it: to its one library when only one was chosen, else to none.

        Args:
            query: The query, the libraries, the filters and the limit.
            caller: The account searching.

        Returns:
            The results.
        """
        result = await self.search_all_libraries(query, caller=caller)
        chosen = [*query.libraries, *([query.library] if query.library else [])]
        await self.meter.count(Operation.SEARCH, chosen)
        return result


@dataclass(frozen=True, slots=True, kw_only=True)
class MeteredQueryDocs:
    """Retrieval's ``QueryDocs`` (MCP ``query-docs``, REST ``/c7/docs``), counted as a search."""

    query_docs: QueryDocs
    """Retrieval's use case."""
    meter: Meter
    """Counts the search."""

    async def __call__(
        self, query: QueryDocsQuery, *, caller: str | None = None
    ) -> QueryDocsResult:
        """Look the docs up, then count it.

        Args:
            query: The library ID and the question.
            caller: The account asking.

        Returns:
            The chunks that fit the budget.
        """
        result = await self.query_docs(query, caller=caller)
        await self.meter.count(Operation.SEARCH, [result.library])
        return result
