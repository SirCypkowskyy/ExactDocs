"""The read tools, callable only inside ``run_code``."""

from collections.abc import Awaitable, Callable, Sequence

from pydantic_ai import RunContext

from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._reads import Reads, guarded
from exactdocs.retrieval.adapters.driven.ai_explorer_sdk._results import (
    ArticleItem,
    ArticleOutlineResult,
    ArticleRead,
    ChunkRead,
    OutlineHeading,
    SearchHitItem,
)
from exactdocs.retrieval.constants._agents import (
    AGENT_SEARCH_LIMIT,
)
from exactdocs.retrieval.models import (
    Outline,
    OutlineNode,
)
from exactdocs.retrieval.ports.driven import DocsBrowser


async def list_articles(ctx: RunContext[Reads[DocsBrowser]], prefix: str = "") -> list[ArticleItem]:
    """List the articles of the documentation, by path.

    Args:
        ctx: The run; its ``deps`` reads the version searched.
        prefix: Only articles inside this folder (e.g. ``guide``); empty for every article.

    Returns:
        The articles (at most 200).
    """
    found = await guarded(ctx, lambda browser: browser.list_articles(prefix))
    return [ArticleItem(path=a.path, title=a.title) for a in found]


def _headings(nodes: Sequence[OutlineNode], parents: tuple[str, ...]) -> list[OutlineHeading]:
    """Flatten an outline's tree in document order.

    Args:
        nodes: Sibling headings.
        parents: The headings above them.

    Returns:
        Each heading with its path and chunk, then the headings under it.
    """
    flat: list[OutlineHeading] = []
    for node in nodes:
        path = (*parents, node.heading)
        chunk = None if node.entry is None else str(node.entry.chunk_id)
        flat.append(OutlineHeading(heading_path=list(path), chunk_id=chunk))
        flat.extend(_headings(node.children, path))
    return flat


async def article_outline(ctx: RunContext[Reads[DocsBrowser]], path: str) -> ArticleOutlineResult:
    """Read the headings of one article, each with the chunk that holds it (no body text).

    Args:
        ctx: The run; its ``deps`` reads the version searched.
        path: The article's path, as ``list_articles`` gives it.

    Returns:
        The headings in document order.
    """
    found = await guarded(ctx, lambda browser: browser.article_outline(path))
    if found is None:
        return ArticleOutlineResult(path=path, found=False, headings=[])
    return ArticleOutlineResult(path=path, found=True, headings=outline_headings(found))


def outline_headings(found: Outline) -> list[OutlineHeading]:
    """Flatten an article's outline for the agent: the preamble first, then every heading.

    Args:
        found: The outline.

    Returns:
        Each heading with its path and chunk, in document order.
    """
    headings = _headings(found.sections, ())
    if found.preamble is not None:
        preamble = OutlineHeading(heading_path=[], chunk_id=str(found.preamble.chunk_id))
        headings.insert(0, preamble)
    return headings


async def read_article(ctx: RunContext[Reads[DocsBrowser]], path: str) -> ArticleRead:
    """Read one article's Markdown (long articles are cut; prefer outlines and chunks).

    Args:
        ctx: The run; its ``deps`` reads the version searched.
        path: The article's path, as ``list_articles`` gives it.

    Returns:
        The article's text.
    """
    found = await guarded(ctx, lambda browser: browser.read_article(path))
    if found is None:
        return ArticleRead(path=path, found=False, content="", truncated=False)
    return ArticleRead(path=path, found=True, content=found.content, truncated=found.truncated)


async def read_chunk(ctx: RunContext[Reads[DocsBrowser]], chunk_id: str) -> ChunkRead:
    """Read one chunk (a section of an article) by its ID.

    Args:
        ctx: The run; its ``deps`` reads the version searched.
        chunk_id: An ID an outline or a search returned.

    Returns:
        The chunk's text and where it is.
    """
    found = await guarded(ctx, lambda browser: browser.read_chunk(chunk_id))
    if found is None:
        return ChunkRead(
            chunk_id=chunk_id,
            found=False,
            article_path="",
            heading_path=[],
            content="",
            prev_chunk_id=None,
            next_chunk_id=None,
        )
    row = found.row
    return ChunkRead(
        chunk_id=str(row.chunk_id),
        found=True,
        article_path=row.article_path,
        heading_path=list(found.chunk.heading_path),
        content=found.chunk.content,
        prev_chunk_id=None if row.prev_chunk_id is None else str(row.prev_chunk_id),
        next_chunk_id=None if row.next_chunk_id is None else str(row.next_chunk_id),
    )


async def search_docs(
    ctx: RunContext[Reads[DocsBrowser]], query: str, limit: int = 10
) -> list[SearchHitItem]:
    """Search the documentation with keywords (BM25); identifiers and exact words work best.

    Args:
        ctx: The run; its ``deps`` reads the version searched.
        query: The words to look for.
        limit: How many hits at most (1 to 20).

    Returns:
        The best hits, best first.
    """
    wanted = min(limit, AGENT_SEARCH_LIMIT)
    found = await guarded(ctx, lambda browser: browser.search_docs(query, wanted))
    return [
        SearchHitItem(
            chunk_id=str(hit.chunk_id),
            article_path=chunk.row.article_path,
            heading_path=list(chunk.chunk.heading_path),
            snippet=hit.snippet,
        )
        for hit, chunk in found
    ]


def read_tools() -> tuple[Callable[..., Awaitable[object]], ...]:
    """Name the read tools, callable only inside ``run_code``.

    Returns:
        ``list_articles``, ``article_outline``, ``read_article``, ``read_chunk``, ``search_docs``.
    """
    return (list_articles, article_outline, read_article, read_chunk, search_docs)
