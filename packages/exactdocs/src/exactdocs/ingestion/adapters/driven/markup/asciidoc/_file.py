"""One file while the preprocessor reads it."""

from collections.abc import Iterator
from dataclasses import dataclass, field


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while reading
class SourceFile:
    """One file the preprocessor reads (the article or an included file)."""

    source: str
    """Its repository path."""
    chain: tuple[str, ...]
    """The files that included it, the article first."""
    verbatim: bool
    """It is inside a listing or literal block of the file including it."""
    pending: Iterator[str]
    """Its lines not read yet."""
    out: list[str] = field(default_factory=list)
    """The lines written so far."""
    active: list[bool] = field(default_factory=list)
    """Whether each open conditional keeps its content."""
    delimiter: str | None = None
    """The delimiter of the verbatim block being read, if any."""
    substitute_block: bool = False
    """The verbatim block being read asked for attribute substitution."""
    wants_substitution: bool = False
    """The block attributes just read ask for attribute substitution."""
