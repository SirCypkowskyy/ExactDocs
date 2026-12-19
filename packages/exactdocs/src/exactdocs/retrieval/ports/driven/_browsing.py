"""The read tools the agents call: one version for the explorer, several libraries to answer."""

from collections.abc import Sequence
from typing import Protocol

from exactdocs.retrieval.models import ArticleEntry, ArticleText, Outline, SearchHit, StoredChunk


class DocsBrowser(Protocol):
    """The read tools the agentic explorer may call, all bound to what the caller may see.

    Retrieval implements it (``VersionBrowser``) over the pinned manifest and the search's tag
    filter: the caller's access scope. It reaches the agent as its ``deps``, never as a tool
    argument: the model never names a library, a version or a tag, so it cannot widen what it
    reads. Every call is recorded as a step of the explored path, and as a read of the run's
    trace (``AgentReads``).
    """

    async def list_articles(self, prefix: str = "") -> Sequence[ArticleEntry]:
        """List the version's articles under a folder.

        Args:
            prefix: A folder; empty for every article.

        Returns:
            At most ``AGENT_LIST_LIMIT`` articles, by path.
        """
        ...

    async def article_outline(self, path: str) -> Outline | None:
        """Read an article's heading tree, with the chunk holding each heading.

        Args:
            path: The article's path.

        Returns:
            The outline, or ``None`` when the version has no such article.
        """
        ...

    async def read_article(self, path: str) -> ArticleText | None:
        """Read an article's Markdown.

        Args:
            path: The article's path.

        Returns:
            Its text, possibly cut, or ``None`` when the version has no such article.
        """
        ...

    async def read_chunk(self, chunk_id: str) -> StoredChunk | None:
        """Read one chunk of the version.

        Args:
            chunk_id: Its ID.

        Returns:
            The chunk, or ``None`` when the version has no such chunk.
        """
        ...

    async def search_docs(self, query: str, limit: int) -> Sequence[tuple[SearchHit, StoredChunk]]:
        """Search the version with BM25, within the search's tag filter.

        Args:
            query: The words to look for.
            limit: How many hits at most (capped at ``AGENT_SEARCH_LIMIT``).

        Returns:
            The best hits with their chunks, best first.
        """
        ...

    async def admit(self, chunk_ids: Sequence[str]) -> Sequence[str]:
        """Keep the chunk IDs the caller may be answered with: the agent's output guardrail.

        Args:
            chunk_ids: The chunk IDs the agent answers with, as the model wrote them.

        Returns:
            Those the pinned version holds and the tag filter keeps, in order, once each.
        """
        ...


class LibrariesBrowser(Protocol):
    """The read tools of the answering agent (#428): several libraries, each at one version.

    Retrieval implements it (``LibrariesScope``) over the default versions of the libraries the
    caller chose and may read, with AI on, under the call's tag filter. It reaches the agent as its
    ``deps``: a tool argument may name a library, but only one of this scope, and nothing else
    (another library, a version, a tag) can be named. A library outside the scope reads as not
    found.
    """

    def libraries(self) -> Sequence[tuple[str, str]]:
        """Name the libraries of the scope.

        Returns:
            ``(library, version)`` of each, in the order chosen.
        """
        ...

    async def search_docs(
        self, query: str, library: str | None, limit: int
    ) -> Sequence[tuple[str, SearchHit, StoredChunk]]:
        """Search the scope (or one library of it) with BM25, within the tag filter.

        Args:
            query: The words to look for.
            library: One library of the scope; ``None`` for all of them in one ranking.
            limit: How many hits at most.

        Returns:
            ``(library, hit, chunk)`` of the best hits, best first.
        """
        ...

    async def list_articles(self, library: str, prefix: str = "") -> Sequence[ArticleEntry]:
        """List a library's articles under a folder.

        Args:
            library: A library of the scope.
            prefix: A folder; empty for every article.

        Returns:
            The articles; none for a library outside the scope.
        """
        ...

    async def article_outline(self, library: str, path: str) -> Outline | None:
        """Read an article's heading tree.

        Args:
            library: A library of the scope.
            path: The article's path.

        Returns:
            The outline, or ``None`` when the library is outside the scope or has no such article.
        """
        ...

    async def read_chunk(self, library: str, chunk_id: str) -> StoredChunk | None:
        """Read one chunk.

        Args:
            library: A library of the scope.
            chunk_id: Its ID.

        Returns:
            The chunk (cut for the agent), or ``None`` when it is not in the scope.
        """
        ...

    async def admit(self, cited: Sequence[tuple[str, str]]) -> Sequence[tuple[str, str]]:
        """Keep the ``(library, chunk ID)`` pairs the scope holds and the tag filter keeps.

        Args:
            cited: The agent's citations, as the model wrote them.

        Returns:
            The admitted pairs, in order, once each, each library as the scope spells it.
        """
        ...
