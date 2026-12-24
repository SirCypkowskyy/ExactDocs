"""What a search asks of Weaviate: the distance, the boosts and the filters."""

from collections.abc import Collection

from weaviate.classes.config import VectorDistances
from weaviate.classes.query import Filter
from weaviate.collections.classes.filters import _Filters

from exactdocs.retrieval.constants._search_servers import WEAVIATE_TEXT_FIELDS
from exactdocs.retrieval.models import TagFilter, TagMatch, VectorMetric


def distance_of(metric: VectorMetric) -> VectorDistances:
    """Map a space's metric to Weaviate's distance.

    Args:
        metric: The space's metric.

    Returns:
        Weaviate's distance of the same name.
    """
    match metric:
        case VectorMetric.COSINE:
            return VectorDistances.COSINE


def boosted() -> list[str]:
    """Return the properties BM25 searches, each with its boost (``heading^20``...).

    Returns:
        The query properties.
    """
    return [f"{name}^{weight:g}" for name, weight in WEAVIATE_TEXT_FIELDS.items()]


def search_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> _Filters:
    """Filter a query to these versions and the tag filter (applied before ranking).

    Args:
        manifest_ids: The versions searched; at least one.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The Weaviate filter.
    """
    where = Filter.by_property("manifest_id").contains_any(list(manifest_ids))
    if tag_filter.tags and tag_filter.match is TagMatch.ALL:
        where &= Filter.by_property("tags").contains_all(list(tag_filter.tags))
    elif tag_filter.tags:
        where &= Filter.by_property("tags").contains_any(list(tag_filter.tags))
    return where


def matching(terms: Collection[str]) -> _Filters:
    """Filter to the objects any of these terms occurs in (what BM25 matches, uncapped).

    Args:
        terms: The query's terms; at least one.

    Returns:
        The Weaviate filter.
    """
    return Filter.any_of(
        [Filter.by_property(name).contains_any(list(terms)) for name in WEAVIATE_TEXT_FIELDS]
    )
