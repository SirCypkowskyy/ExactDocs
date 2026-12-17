"""What writing one DocBook file as Markdown knows and collects."""

from dataclasses import dataclass, field
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type


@dataclass(
    slots=True, kw_only=True
)  # conventions: allow-mutable-dataclass -- collects as it writes
class Context:
    """One DocBook file's headings and anchors, and the footnotes and notes its writing collects."""

    headings: dict[Element, tuple[int, str]] = field(default_factory=dict)
    """Each titled section's heading level and text, as Markdown."""
    anchors: dict[str, tuple[str, str]] = field(default_factory=dict)
    """Each titled section's ``id``: its title as plain text and its heading's anchor."""
    footnotes: list[str] = field(default_factory=list)
    """Footnote texts in order, as Markdown; ``[^n]`` refers to the n-th."""
    notes: list[str] = field(default_factory=list)
    """What was not converted, in words for users."""
