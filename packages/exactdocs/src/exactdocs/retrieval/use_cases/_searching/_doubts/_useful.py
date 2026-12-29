"""Leave out results that tell the reader nothing: bare headings and repeated text (#1202)."""

from collections.abc import Mapping
from dataclasses import replace

from exactdocs.retrieval.constants._doubts import ATX_HEADING
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    Chunk,
    ChunkId,
    ModeChoice,
    PipelineAnswer,
    RerankWith,
    SearchableVersion,
    StoredChunk,
)
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._results import chunks_of, weak_match


async def useful_hits(
    chunks: ChunkRepository,
    version: SearchableVersion,
    answer: PipelineAnswer,
    read: Mapping[ChunkId, StoredChunk],
) -> tuple[PipelineAnswer, Mapping[ChunkId, StoredChunk]]:
    """Keep the hits with text of their own, each text once, at its best rank.

    A text repeated in the same article under another heading path stays: there the heading tells
    the two apart (``Returns`` of two functions).

    Args:
        chunks: The chunk store.
        version: The version searched: chunks come from its manifest only.
        answer: The ranking, a few hits deeper than shown.
        read: Chunks read earlier in this search, by ID.

    Returns:
        The hits kept, best first (the answer's counts still cover those left out: they
        matched); and the chunks read, by ID, for the later stages.
    """
    stored = await chunks_of(chunks, version, answer, read)
    seen: dict[str, tuple[str, set[tuple[str, ...]]]] = {}  # its first article, the paths kept
    kept = []
    for hit in answer.hits:
        if hit.chunk_id in stored:  # one gone since the search is the caller's to count
            chunk = stored[hit.chunk_id].chunk
            if _bare_heading(chunk):
                continue
            article, path = stored[hit.chunk_id].row.article_path, chunk.heading_path
            first, paths = seen.setdefault(chunk.content.strip(), (article, set()))
            if first != article or path in paths:
                continue
            paths.add(path)
        kept.append(hit)
    return replace(answer, hits=tuple(kept)), stored


def rated(answer: PipelineAnswer, kept: PipelineAnswer, choice: ModeChoice) -> PipelineAnswer:
    """Say whether the best hit kept is weak: the reranker may have liked a bare heading best.

    Args:
        answer: The search's answer, its reranked hits first.
        kept: The same without the hits left out; at least one is kept.
        choice: The search's choice, which names the reranker's or the judge's model.

    Returns:
        ``kept``, its ``weak_match`` that of its best hit; ``None`` when no measured reranker
        scored that hit.
    """
    if answer.weak_match is None or kept.hits[0] not in answer.hits[: answer.reranked]:
        return replace(kept, weak_match=None)
    role = ModelRole.JUDGE if choice.reranker is RerankWith.JUDGE else ModelRole.RERANKER
    return replace(kept, weak_match=weak_match(choice.models.get(role), kept.hits[0].score))


def _bare_heading(chunk: Chunk) -> bool:
    """Tell whether a chunk holds only headings: ``## Title`` lines, or its own one underlined.

    Args:
        chunk: The chunk.

    Returns:
        True when every line that is not blank is a heading.
    """
    lines = [line for line in chunk.content.splitlines() if line.strip()]
    if set("".join(lines[1:]).strip()) in ({"="}, {"-"}) and chunk.heading_path:
        return lines[0].strip() == chunk.heading_path[-1]
    return all(ATX_HEADING.match(line) for line in lines)
