"""The refusal or failure reported to the operator."""


class MoveError(RuntimeError):
    """The move cannot be done; the message says why and what to do. Nothing was kept."""
