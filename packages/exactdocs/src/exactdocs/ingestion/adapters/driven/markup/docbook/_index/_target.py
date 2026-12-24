"""What a cross reference to an element with an ``id`` needs to know."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class Target:
    """An element with an ``id``."""

    path: str
    """The article it is in."""
    anchor: str
    """The anchor of the heading it is, or is under; empty before the first heading."""
    label: str
    """What a reference to it shows: its ``xreflabel``, title or term; empty without one."""
    text: str
    """Its own words when it is part of running text (an ``endterm`` shows them), else empty."""
