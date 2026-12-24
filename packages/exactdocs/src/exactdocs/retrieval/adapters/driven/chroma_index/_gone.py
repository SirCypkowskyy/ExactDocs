"""The error of a collection that is not there."""


class GoneError(Exception):
    """A collection was not there (dropped behind the backend's back, or never made)."""
