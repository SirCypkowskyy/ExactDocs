"""What a search asks of Qdrant: the distance and the filter."""

from collections.abc import Collection

from qdrant_client import models

from exactdocs.retrieval.models import TagFilter, TagMatch, VectorMetric


def distance_of(metric: VectorMetric) -> models.Distance:
    """Map a space's metric to Qdrant's distance.

    Args:
        metric: The space's metric.

    Returns:
        Qdrant's distance of the same name.
    """
    match metric:
        case VectorMetric.COSINE:
            return models.Distance.COSINE


def search_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> models.Filter:
    """Filter a search to these versions and the tag filter (applied before ranking).

    Args:
        manifest_ids: The versions searched.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The Qdrant filter.
    """
    must: list[models.Condition] = [
        models.FieldCondition(key="manifest_id", match=models.MatchAny(any=list(manifest_ids)))
    ]
    if tag_filter.tags and tag_filter.match is TagMatch.ALL:
        must += [
            models.FieldCondition(key="tags", match=models.MatchValue(value=t))
            for t in tag_filter.tags
        ]
    elif tag_filter.tags:
        must.append(
            models.FieldCondition(key="tags", match=models.MatchAny(any=list(tag_filter.tags)))
        )
    return models.Filter(must=must)
