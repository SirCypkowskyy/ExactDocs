"""An import or sync that failed after the server accepted it."""

from exactdocs.bootstrap.cli.client import ClientError


class ImportFailedError(ClientError):
    """An import job (or a sync) ended badly; the library itself is fine."""
