"""Recoverable failures to report to the CLI user."""


class ClientError(Exception):
    """Something the user can fix; ``str(error)`` is the whole message, safe to print."""
