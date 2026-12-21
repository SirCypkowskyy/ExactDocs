"""Text values whose documentation lists their alternatives, which belong in an enumeration."""

from archcheck.closed_sets._documented_enums import candidates, documented_enums, exception_key
from archcheck.closed_sets._text_aliases import text_aliases
from archcheck.closed_sets._text_tuples import text_tuples
from archcheck.closed_sets._value_lists import listed_values

__all__ = [
    "candidates",
    "documented_enums",
    "exception_key",
    "listed_values",
    "text_aliases",
    "text_tuples",
]
