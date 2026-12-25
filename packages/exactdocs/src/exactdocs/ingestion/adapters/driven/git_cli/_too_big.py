"""``OutputTooBigError``: a git step printed more than its cap."""

from exactdocs.ingestion.errors import RepositoryUnreachableError


class OutputTooBigError(RepositoryUnreachableError):
    """A git step printed more than its cap."""
