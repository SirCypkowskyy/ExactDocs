"""An article's value of a sort field, as the store compares it."""

from exactdocs.catalog.models import ManifestEntry


def entry_value(entry: ManifestEntry, field: str) -> str | int:
    """Return an entry's value of a sort field, as the store compares it.

    Args:
        entry: The article's entry.
        field: `path`, `title` or `size`.

    Returns:
        The path, the lower-cased title or the size.
    """
    return {"path": entry.path, "title": entry.title.lower(), "size": entry.size}[field]
