"""``KnownLibrary``: a library that exists."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownLibrary:
    """A library that exists, as ``add_docs`` needs it."""

    id: str
    """Its canonical ID."""
    source_url: str
    """The repository it imports from."""
    versions: Mapping[str, str] = field(default_factory=dict)
    """The commit of each imported version, by ref."""
    include_paths: Sequence[str] = ()
    """Its include paths, as stored; empty: every article file."""
    exclude_paths: Sequence[str] = ()
    """Its exclude paths, as stored."""
    tag_rules: Sequence[tuple[str, str]] = ()
    """Its tag rules, as stored: (pattern, tag)."""
