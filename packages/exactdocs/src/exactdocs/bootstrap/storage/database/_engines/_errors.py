"""What a writing transaction raises when it does not get its turn."""


class WriteTurnTimeoutError(RuntimeError):
    """On PostgreSQL, a writing transaction waited longer than ``WRITE_LOCK_TIMEOUT_MS``."""
