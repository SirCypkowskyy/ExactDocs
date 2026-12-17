"""Partial failure of a sources apply operation."""

from exactdocs.bootstrap.cli.client import ClientError

# --- the sources file (exactdocs.sources.yaml) ----------------------------------------------


class SourcesFailedError(ClientError):
    """Apply ran, but at least one library has an error; the others were applied."""
