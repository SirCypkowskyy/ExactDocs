"""An article's value of a sort field, as the store compares it."""

from exactdocs.catalog.constants import ARTICLE_SORT_FIELDS, ArticleSortField
from exactdocs.catalog.models import ManifestEntry
from exactdocs_kernel import InvalidSortError, Sort


def article_sort_field(sort: Sort) -> ArticleSortField:
    """Name the field of a sort that ``parse_sort`` checked against ``ARTICLE_SORT_FIELDS``.

    Args:
        sort: The sort of an articles list.

    Returns:
        Its field, as the article sort field it is.

    Raises:
        InvalidSortError: The field is none of them, which ``parse_sort`` refuses first.
    """
    for field in ARTICLE_SORT_FIELDS:
        if field == sort.field:
            return field
    raise InvalidSortError(sort.field, ARTICLE_SORT_FIELDS)


def entry_value(entry: ManifestEntry, field: ArticleSortField) -> str | int:
    """Return an entry's value of a sort field, as the store compares it.

    Args:
        entry: The article's entry.
        field: `path`, `title` or `size`.

    Returns:
        The path, the lower-cased title or the size.
    """
    return {"path": entry.path, "title": entry.title.lower(), "size": entry.size}[field]
