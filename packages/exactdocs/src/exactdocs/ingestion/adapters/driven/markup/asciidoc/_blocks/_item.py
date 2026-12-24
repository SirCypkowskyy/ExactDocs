"""An item of an AsciiDoc list."""

from dataclasses import dataclass, field


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- grows while parsing
class Item:
    """One list item while its list is read."""

    marker: str
    """Its marker, normalised (``*``, ``**``, ``.``, ``1.``, ``::``, ``<>``...)."""
    text: list[str] = field(default_factory=list)
    """Its text lines (for a description item, the definition)."""
    term: str | None = None
    """A description item's term."""
    checked: bool | None = None
    """A checklist item's box."""
    blocks: list[str] = field(default_factory=list)
    """Blocks attached with ``+``, as Markdown."""
    children: list[Item] = field(default_factory=list)
    """The items of the list nested in it."""
