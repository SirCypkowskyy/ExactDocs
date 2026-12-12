"""Dataclasses without `frozen=True, slots=True, kw_only=True` and without a marker."""

import dataclasses
from dataclasses import dataclass
from dataclasses import dataclass as dc


@dataclass
class Bare:
    """No flags."""


@dataclass(frozen=True, slots=True)
class Positional:
    """No kw_only."""


@dataclasses.dataclass(slots=True, kw_only=True)
class Mutable:
    """No frozen."""


@dataclass(frozen=False, slots=True, kw_only=True)
class ExplicitlyMutable:
    """A flag set to False is missing, too."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-dict -- not the missing flag
class WrongMarker:
    """The marker excuses `slots`, but `frozen` is missing."""


@dc(frozen=True)
class Aliased:
    """`dataclass` imported under another name."""
