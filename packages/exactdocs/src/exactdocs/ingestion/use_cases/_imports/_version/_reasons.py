"""Why an import left a file out, in words for users: an image too large, a markup not converted."""

from typing import Literal

from exactdocs.ingestion.errors import FilesOverBudgetError, RepositoryTooLargeError
from exactdocs.ingestion.models import is_restructuredtext


def too_large(error: FilesOverBudgetError | RepositoryTooLargeError) -> str:
    """Why an image outside the selection was not fetched: its budget, or the limit that tripped.

    Args:
        error: What ``fetch_files`` raised for that one image.

    Returns:
        The skip's reason, naming the setting when a setting's limit tripped (#703). It makes no
        promise: raising that setting may still leave an image over ``EXACTDOCS_MAX_IMAGE_BYTES``.
    """
    if isinstance(error, FilesOverBudgetError):
        return "larger than what is left of the version's image budget"
    return f"over the fetch limit {error.setting}"


def markup_name(path: str) -> Literal["reStructuredText", "AsciiDoc"]:
    """Name an article's markup in words for users.

    Args:
        path: The article's repository path.

    Returns:
        ``reStructuredText`` or ``AsciiDoc``.
    """
    return "reStructuredText" if is_restructuredtext(path) else "AsciiDoc"
