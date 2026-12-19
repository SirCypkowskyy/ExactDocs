"""A sign-in attempt that did not get its turn."""


class TurnTimeoutError(Exception):
    """A sign-in attempt waited ``turn_timeout`` for its turn on its keys without getting it."""
