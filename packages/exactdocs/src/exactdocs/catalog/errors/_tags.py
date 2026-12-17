"""Errors about tags: a filter on them, and tags typed by hand."""

from exactdocs_kernel import MAX_TAGS, ValidationError


class InvalidTagFilterError(ValidationError):
    """A tag filter holds a value that cannot be a tag, or too many values."""

    code = "invalid_tag_filter"


class InvalidManualTagsError(ValidationError):
    """Tags typed by hand hold a value that cannot be a tag, or too many values."""

    code = "invalid_tags"

    def __init__(self) -> None:
        """Create the error with its fixed message, which names the most tags allowed."""
        super().__init__(f"tags must be valid tags, at most {MAX_TAGS} of them")
