"""Tags as a search or a question sends them: split, normalized, without repeats."""

from exactdocs_kernel import normalize_tag


def normalize_tags(value: object) -> object:
    """Split on commas and normalize like ingestion stores tags; drop blanks and repeats.

    Args:
        value: The tags as sent; anything but a list or tuple of strings is left to validation.

    Returns:
        The normalized tags, in order, or ``value`` unchanged.

    Raises:
        ValueError: A tag is not a valid tag.
    """
    if not isinstance(value, list | tuple):
        return value
    if not all(isinstance(v, str) for v in value):
        return value
    parts = [p for v in value for p in v.split(",") if p.strip()]
    tags = [normalize_tag(p) for p in parts]
    if None in tags:
        message = "tags must be valid tags"
        raise ValueError(message)
    return list(dict.fromkeys(tags))
