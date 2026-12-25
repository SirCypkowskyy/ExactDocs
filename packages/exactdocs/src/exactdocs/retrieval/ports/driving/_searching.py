"""What people and agents ask when they search, read and ask: the ports HTTP and MCP serve."""

from typing import Protocol

from exactdocs.retrieval.dtos import (
    AnswerAvailabilityOut,
    AnswerQuery,
    AnswerResult,
    ArticleOutlineOut,
    ArticleOutlineQuery,
    ChunkOut,
    ModesOut,
    QueryDocsQuery,
    QueryDocsResult,
    ReadChunkQuery,
    ResolvedLibraryOut,
    ResolveLibraryIdQuery,
    ResolveLibraryIdResult,
    ResolveLibraryNameQuery,
    SearchAllQuery,
    SearchAllResult,
    SearchDocsQuery,
    SearchDocsResult,
    SearchDocsTextResult,
)
from exactdocs.retrieval.kinds import Detail
from exactdocs.retrieval.ports.driven import AnswerProgress


class SearchDocs(Protocol):
    """Search within one library version (the default one without a ref).

    Raises ``VersionNotIndexedError`` for an unknown version, naming the library's versions; a
    known version without matches gives an empty ``results``. Never answers from another version:
    a ref that differs from an imported one only by a leading ``v`` is that version, with a note
    (#605).
    """

    async def __call__(
        self, query: SearchDocsQuery, *, caller: str | None = None
    ) -> SearchDocsResult:
        """Run the use case.

        Args:
            query: The search.
            caller: The account searching (an API token's or a session's); ``None`` for a stdio
                MCP process. Its LLM searches are rate limited and its spend counted to it.

        Returns:
            The results of the one version searched.
        """
        ...


class SearchDocsText(Protocol):
    """Search as ``SearchDocs`` does, for ``search_docs``' text (#748).

    It also gives the results' chunks, in the search's rank, and the text's budget.
    """

    async def __call__(
        self, query: SearchDocsQuery, *, detail: Detail = Detail.CONCISE, caller: str | None = None
    ) -> SearchDocsTextResult:
        """Run the use case.

        Args:
            query: The search.
            detail: How much text the call asked for; an operator's budget overrides it.
            caller: The account searching, as for ``SearchDocs``.

        Returns:
            The results, their chunks in the search's rank, and the text's budget.
        """
        ...


class AnswerQuestion(Protocol):
    """Answer a question from the default versions of chosen libraries with an agent (#428).

    The agent runs on the instance's ``llm`` role, bounded like an agentic search
    (``[ai.agentic]``, the budgets, the LLM search rate limit), reading only libraries the caller
    may read (roles and the API token's scope) with AI on. Every cited chunk is checked against
    those libraries' versions. Raises ``UnavailableModeError`` without an ``llm`` role and
    ``VersionNotIndexedError`` for a chosen library without a readable default version. A limit,
    a budget, a loop or a failure never raises: the result says why in ``fallback_reason``.
    """

    async def __call__(
        self,
        query: AnswerQuery,
        *,
        caller: str | None = None,
        progress: AnswerProgress | None = None,
    ) -> AnswerResult:
        """Run the use case.

        Args:
            query: The question, the libraries and the filters.
            caller: The account asking: its spend and rate limit.
            progress: Hears each tool call (a progress stream); none by default.

        Returns:
            The answer and its sources, with what the run used.
        """
        ...


class GetAnswerAvailability(Protocol):
    """Say whether agentic answers can run now, and why not (#428)."""

    async def __call__(self) -> AnswerAvailabilityOut:
        """Run the use case.

        Returns:
            Whether they can, why not, and the tool-call limit.
        """
        ...


class SearchAllLibraries(Protocol):
    """Search the default version of every library at once (or of the chosen ones).

    Each result names its library and version, and its BM25 and vector ranks; ``libraries``
    counts the matches per library over all of them, also when ``library`` narrows the results.
    A version other than a library's default never answers. ``mode`` is ``bm25``, ``vector`` or
    ``hybrid``; a mode that cannot run raises ``UnavailableModeError``. Raises
    ``VersionNotIndexedError`` for a chosen library that has no readable default version.
    """

    async def __call__(
        self, query: SearchAllQuery, *, caller: str | None = None
    ) -> SearchAllResult:
        """Run the use case.

        Args:
            query: The query, the mode, the libraries, the filters and the limit.
            caller: The account searching (a paid query embedding counts to it).

        Returns:
            The results across libraries, best first, and the matches per library.
        """
        ...


class ReadChunk(Protocol):
    """Read one chunk verbatim by its ID; the ID names its version, so nothing else is needed.

    Only the version's active manifest is served. Raises ``StaleChunkError`` for an ID of a
    superseded manifest of a version that still exists, and ``ChunkNotFoundError`` for an ID
    nobody serves (unknown, still pending, or collected).
    """

    async def __call__(self, query: ReadChunkQuery) -> ChunkOut:
        """Run the use case.

        Args:
            query: The chunk ID.

        Returns:
            The chunk verbatim, with its place in the article and its version.
        """
        ...


class ArticleOutline(Protocol):
    """Return an article's heading tree with the chunk ID of each heading, without any text.

    Version is a hard filter: raises ``VersionNotIndexedError`` for a version that is not
    imported and ``ArticleNotFoundError`` for a path the version does not have, never answering
    from another version (a ref that differs from an imported one only by a leading ``v`` is that
    version, with a note; #605). Needs no AI configuration: it reads only stored chunk rows.
    """

    async def __call__(self, query: ArticleOutlineQuery) -> ArticleOutlineOut:
        """Run the use case.

        Args:
            query: The library, the exact ref (or none for the default version) and the path.

        Returns:
            The heading tree with a chunk ID per heading and the version that answered.
        """
        ...


class ResolveLibraryId(Protocol):
    """Find libraries by name, like context7's ``resolve-library-id``.

    Matches the name against library IDs, titles and descriptions in memory, then ranks the best
    candidates by how many chunks of their default version match ``query``. Never searches a
    version other than the default one.
    """

    async def __call__(self, query: ResolveLibraryIdQuery) -> ResolveLibraryIdResult:
        """Run the use case.

        Args:
            query: The library name and what the caller wants to look up.

        Returns:
            The matching libraries, best first.
        """
        ...


class ResolveLibraryName(Protocol):
    """Pick the one library a name means, where a tool wants a library ID (#573).

    Names are matched as ``resolve-library-id`` matches them, among the libraries the caller may
    read; the only library at the best match wins. No match, or several equal ones, is an error
    that says so and lists the candidate IDs.
    """

    async def __call__(self, query: ResolveLibraryNameQuery) -> ResolvedLibraryOut:
        """Run the use case.

        Args:
            query: The name.

        Returns:
            The library's ID.
        """
        ...


class QueryDocs(Protocol):
    """Return documentation for a context7-style library ID, within a size budget.

    `/owner/repo` is the default version, `/owner/repo/<ref>` exactly that ref (or the version it
    names but for a leading ``v``, with a note; #605); raises ``VersionNotIndexedError`` for a
    version that is not imported and never answers from another.
    Only whole chunks are returned, best first, within the configured budget; one too large to fit
    is listed as a pointer for ``read_chunk``. ``language`` only reorders the best matches (chunks
    with code in it first); it never filters, and a chunk ranked beyond the candidates is not seen.
    """

    async def __call__(
        self, query: QueryDocsQuery, *, caller: str | None = None
    ) -> QueryDocsResult:
        """Run the use case.

        Args:
            query: The library ID and the question.
            caller: The account asking; ``None`` for a stdio MCP process.

        Returns:
            Whole chunks of the one version, best first, within the budget.
        """
        ...


class ListModes(Protocol):
    """List the retrieval modes the instance can run now, outside any library's settings."""

    async def __call__(self) -> ModesOut:
        """Run the use case.

        Returns:
            The modes a search of one library may name.
        """
        ...
