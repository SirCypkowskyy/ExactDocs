"""One occurrence of a module rule."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class Finding:
    """Identify an occurrence independently of its line for future debt comparisons."""

    path: str
    """Repository-relative source path."""
    line: int
    """Location for humans."""
    rule: str
    """Stable rule name."""
    symbol: str
    """Offending symbol, import target or metric."""
    value: int = 1
    """Observed size, degree or multiplicity."""
