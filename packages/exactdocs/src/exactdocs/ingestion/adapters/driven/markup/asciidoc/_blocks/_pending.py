"""What the lines before an AsciiDoc block say about it."""

from dataclasses import dataclass, field


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class Pending:
    """What the lines before a block said about it: its attributes, ID and title."""

    positional: list[str] = field(default_factory=list)
    """The attribute list's positional values (the style first)."""
    named: dict[str, str] = field(default_factory=dict)
    """Its named values."""
    anchor: str | None = None
    """The block's ID."""
    title: str | None = None
    """The block's title (``.Title``)."""

    @property
    def style(self) -> str:
        """The block's style: the first positional value ('' for none)."""
        return self.positional[0] if self.positional else ""
