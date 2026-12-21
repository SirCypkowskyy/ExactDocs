"""What a search across libraries keeps, shows and counts, once it is ranked."""

from collections.abc import Mapping, Sequence

from exactdocs.retrieval.constants._modes import RRF_DEPTH
from exactdocs.retrieval.dtos import (
    CoverageOut,
    LibraryFacetOut,
    LibrarySearchResultOut,
    SearchAllQuery,
)
from exactdocs.retrieval.models import (
    ManifestHit,
    ResultGrouping,
    RetrievalMode,
    SearchableVersion,
    convex_fusion_across_manifests,
)
from exactdocs.retrieval.use_cases._across._nearest import Nearest
from exactdocs.retrieval.use_cases._across._ranked import Ranked
from exactdocs.retrieval.use_cases._results import grouped
from exactdocs_kernel import inside


def ranked_across(
    mode: RetrievalMode, found: Sequence[ManifestHit], near: Nearest, limit: int
) -> tuple[list[Ranked], int, bool]:
    """Keep the best ``limit`` chunks of a search across libraries, in the mode answering.

    Args:
        mode: The mode answering.
        found: BM25's hits, best first (none for ``vector``); one more than kept when cut short.
        near: The vector ranking (for ``vector`` and ``hybrid``).
        limit: How many to keep.

    Returns:
        The kept chunks, best first; how many candidates were looked at; and whether nothing
        more matched.
    """
    match mode:
        case RetrievalMode.VECTOR:
            kept = [
                Ranked(manifest_id=m, chunk_id=h.chunk_id, score=1.0 - h.distance, vector_rank=rank)
                for rank, (m, h) in enumerate(near.hits[:limit], start=1)
            ]
            return kept, len(near.hits), len(near.hits) <= limit
        case RetrievalMode.HYBRID:
            by_key = {(f.manifest_id, f.hit.chunk_id): f.hit for f in found}
            fused = convex_fusion_across_manifests(
                [((f.manifest_id, f.hit.chunk_id), f.hit.score) for f in found[:RRF_DEPTH]],
                [((m, h.chunk_id), 1.0 - h.distance) for m, h in near.hits],
            )
            kept = [
                Ranked(
                    manifest_id=f.manifest_id,
                    chunk_id=f.chunk_id,
                    score=f.score,
                    bm25_rank=f.bm25_rank,
                    vector_rank=f.vector_rank,
                    hit=by_key.get((f.manifest_id, f.chunk_id)),
                )
                for f in fused[:limit]
            ]
            cut = len(found) > RRF_DEPTH or len(near.hits) >= RRF_DEPTH
            return kept, len(fused), not cut and len(fused) <= limit
        case _:
            kept = [
                Ranked(
                    manifest_id=f.manifest_id,
                    chunk_id=f.hit.chunk_id,
                    score=f.hit.score,
                    bm25_rank=rank,
                    hit=f.hit,
                )
                for rank, f in enumerate(found[:limit], start=1)
            ]
            return kept, len(found), len(found) <= limit


def coverage_across(
    query: SearchAllQuery,
    results: Sequence[LibrarySearchResultOut],
    candidates: int,
    *,
    complete: bool,
) -> CoverageOut:
    """Say how much a search across libraries looked at, once its ``path_prefix`` is applied.

    Args:
        query: The search, with its limit and prefix.
        results: The chunks read from the ranking, best first, before the prefix.
        candidates: Matching chunks looked at (their chunks still there).
        complete: Whether the ranking held every match.

    Returns:
        The coverage, complete only when the ranking held every match and they all fit the
        limit: a prefix or a quoted phrase ranks deeper than the limit (#695). With a prefix,
        the matches inside it.
    """
    if not query.path_prefix:
        complete = complete and len(results) <= query.limit
        return CoverageOut(candidates=candidates, reranked=0, complete=complete)
    kept = sum(1 for r in results if inside(r.article_path, query.path_prefix))
    return CoverageOut(candidates=kept, reranked=0, complete=complete and kept <= query.limit)


def facets(
    counts: Mapping[str, int], searched: Mapping[str, SearchableVersion]
) -> list[LibraryFacetOut]:
    """Count the matches of each searched library, most first.

    Args:
        counts: BM25 matches by manifest.
        searched: The versions counted, by manifest.

    Returns:
        A facet per library with at least one match.
    """
    return sorted(
        (
            LibraryFacetOut(
                library=searched[m].library,
                version=searched[m].version,
                commit_sha=searched[m].commit_sha,
                matches=n,
            )
            for m, n in counts.items()
            if m in searched and n > 0
        ),
        key=lambda f: (-f.matches, f.library),
    )


def shown_across(
    query: SearchAllQuery, results: Sequence[LibrarySearchResultOut]
) -> list[LibrarySearchResultOut]:
    """Keep the results of a search across libraries that are shown, grouped as asked.

    Args:
        query: The search (its path prefix, limit and grouping).
        results: The ranked results, best first.

    Returns:
        Those under the prefix, at most ``limit``, grouped by library and article when asked.
    """
    shown = [r for r in results if inside(r.article_path, query.path_prefix)][: query.limit]
    if query.group_by is ResultGrouping.ARTICLE:
        return grouped(shown, lambda r: f"{r.library}\n{r.article_path}")
    return shown
