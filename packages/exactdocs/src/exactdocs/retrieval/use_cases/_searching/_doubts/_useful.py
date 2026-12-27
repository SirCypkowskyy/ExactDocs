"""Leave out results that tell the reader nothing: bare headings and repeated text (#1202)."""

from collections.abc import Mapping
from dataclasses import replace

from exactdocs.retrieval.models import ChunkId, PipelineAnswer, SearchableVersion, StoredChunk
from exactdocs.retrieval.ports.driven import ChunkRepository
from exactdocs.retrieval.use_cases._results import chunks_of


async def useful_hits(
    chunks: ChunkRepository,
    version: SearchableVersion,
    answer: PipelineAnswer,
    read: Mapping[ChunkId, StoredChunk],
) -> tuple[PipelineAnswer, Mapping[ChunkId, StoredChunk]]:
    """Keep the hits with text of their own, each text once, at its best rank.

    When every hit is a bare heading they all stay: an empty answer would say that the version
    has no match.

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
    seen: set[str] = set()
    kept = []
    for hit in answer.hits:
        if hit.chunk_id in stored:  # one gone since the search is the caller's to count
            text = stored[hit.chunk_id].chunk.content.strip()
            if _bare_heading(text) or text in seen:
                continue
            seen.add(text)
        kept.append(hit)
    return (replace(answer, hits=tuple(kept)) if seen else answer), stored


def _bare_heading(text: str) -> bool:
    """Tell whether a chunk holds only ATX headings (``## Title``).

    Args:
        text: The chunk's text, stripped.

    Returns:
        True when every line that is not blank is a heading.
    """
    return all(line.lstrip().startswith("#") for line in text.splitlines() if line.strip())
