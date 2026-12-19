"""Failures reported by backup and restore."""


class BackupError(RuntimeError):
    """A backup or restore cannot be done; the message says why and what to do."""
