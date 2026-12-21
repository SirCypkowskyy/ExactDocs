"""One application of a sources file in progress."""

from dataclasses import dataclass, field


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- filled step by step
class Applying:
    """What apply has done so far for one library."""

    jobs: list[str] = field(default_factory=list)
    """The jobs queued."""
    wrote: bool = False
    """Whether a write succeeded: a later failure leaves the library changed, not ``failed``."""
