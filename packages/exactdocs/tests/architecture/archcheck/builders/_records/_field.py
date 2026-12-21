"""What reading one annotated field of a record brings."""

from dataclasses import dataclass

from archcheck.builders._records._record import Record


@dataclass(frozen=True, slots=True, kw_only=True)
class Field:
    """What reading one annotated field brings."""

    modules: frozenset[str]
    """The first-party modules its annotation names."""
    record: Record | None
    """The one record the annotation names, if the read can continue through it."""
