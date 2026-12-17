"""The current and previous keys used to validate sealed values."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class Key:
    """The instance's secret key, and where it comes from."""

    secret: str = field(repr=False)
    """The key."""
    previous: tuple[str, ...] = field(repr=False)
    """``EXACTDOCS_SECRET_KEY_PREVIOUS``, if set: values sealed with it still open."""
    source: str
    """``EXACTDOCS_SECRET_KEY``, or the key file's path."""
