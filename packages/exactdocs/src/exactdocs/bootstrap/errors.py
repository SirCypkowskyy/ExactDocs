"""Errors any part of the composition root raises."""


class StartupError(RuntimeError):
    """The instance cannot start with this configuration; the message says what to change."""
