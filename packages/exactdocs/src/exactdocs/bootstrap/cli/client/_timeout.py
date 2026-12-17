"""A request may still be running after the client stops waiting."""

from exactdocs.bootstrap.cli.client._error import ClientError


class ClientTimeoutError(ClientError):
    """The server did not answer in time; it may still be doing what it was asked."""
