"""Invalid command arguments detected before a request."""

from exactdocs.bootstrap.cli.client import ClientError


class UsageError(ClientError):
    """The command line asks for something that cannot work; nothing was sent."""
