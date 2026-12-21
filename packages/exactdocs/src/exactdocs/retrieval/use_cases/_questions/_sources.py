"""An answer's sources: its citations checked against the scope again."""

from collections.abc import Sequence

from exactdocs.retrieval.constants._agents import MAX_JUSTIFICATION_CHARS, READ_BEFORE_STOP
from exactdocs.retrieval.dtos import AnswerSourceOut
from exactdocs.retrieval.models import (
    AnswerCitation,
    AnswerDraft,
    ChunkId,
    SearchableVersion,
    source_link,
)
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._agentic import model_text
from exactdocs.retrieval.use_cases._answering import LibrariesScope
from exactdocs.retrieval.use_cases._questions._checks import quoted


async def cited_sources(
    chunks: ChunkRepository,
    draft: AnswerDraft,
    browser: LibrariesScope,
    versions: Sequence[SearchableVersion],
    limit: int,
) -> list[AnswerSourceOut]:
    """Check the citations against the scope again and build the sources.

    Args:
        chunks: The versions' chunks.
        draft: The agent's draft.
        browser: The read tools, which know the scope and what the agent read.
        versions: The versions of the scope.
        limit: The most sources.

    Returns:
        The cited chunks the scope holds (or, when the run stopped, those it read), in order,
        once each, at most ``limit``.
    """
    cited = (
        [
            AnswerCitation(library=lib, chunk_id=c, quote=None, reason=READ_BEFORE_STOP)
            for lib, c in browser.read
        ]
        if draft.stopped is not None
        else list(draft.citations)
    )
    admitted = await browser.admit([(c.library, c.chunk_id) for c in cited])
    first: dict[tuple[str, str], AnswerCitation] = {}
    for citation in cited:
        if (library := browser.spelled(citation.library)) is not None:
            first.setdefault((library, citation.chunk_id), citation)
    by_library = {v.library: v for v in versions}
    wanted: dict[str, list[ChunkId]] = {}
    for library, chunk_id in admitted[:limit]:
        wanted.setdefault(by_library[library].manifest_id, []).append(ChunkId(chunk_id))
    stored = await chunks.get_across(wanted)
    sources = []
    for library, chunk_id in admitted[:limit]:
        version = by_library[library]
        chunk = stored.get((version.manifest_id, ChunkId(chunk_id)))
        if chunk is None:
            continue
        citation = first[library, chunk_id]
        sources.append(
            AnswerSourceOut(
                library=version.library,
                version=version.version,
                commit_sha=version.commit_sha,
                chunk_id=chunk_id,
                article_path=chunk.row.article_path,
                heading_path=list(chunk.chunk.heading_path),
                anchor=chunk.chunk.anchor,
                source_url=source_link(version, chunk.row.article_path, chunk.chunk.anchor),
                quote=quoted(citation.quote, chunk.chunk.content),
                reason=model_text(citation.reason, MAX_JUSTIFICATION_CHARS),
            )
        )
    return sources
