"""What writing one DocBook file as Markdown knows and collects."""

from dataclasses import dataclass, field
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._index._lookup import Lookup
from exactdocs.ingestion.constants._markup import _MAX_EXPANDED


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
    blocks: dict[Element, bool] = field(default_factory=dict)
    """Whether each element looked at so far is a block of its own (see ``is_block``)."""
    lookup: Lookup = field(default_factory=Lookup)
    """Finds the elements of other files; finds none until the file's own headings are known."""
    budget: int = _MAX_EXPANDED
    """Characters that entities and cross reference titles may still add: one budget for both,
    so text written more than once cannot multiply the article."""
