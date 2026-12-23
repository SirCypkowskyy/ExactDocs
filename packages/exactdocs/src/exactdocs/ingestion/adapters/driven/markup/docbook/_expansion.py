"""What one file's entity expansion knows and has spent."""

from dataclasses import dataclass, field

from exactdocs.ingestion.constants._markup import _MAX_EXPANDED


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- counts what it adds
class Expansion:
    """The entities one DocBook file declares, and what expanding them used and left out."""

    entities: dict[str, str]
    """Each internal entity's text, by name (the file's own DOCTYPE declares them)."""
    budget: int = _MAX_EXPANDED
    """Characters expansion may still add; references past it stay as written."""
    undefined: dict[str, None] = field(default_factory=dict)
    """Names of the entities left as written because nothing defines them, in order."""
    limits: dict[str, None] = field(default_factory=dict)
    """Which expansion limits were reached, in words for users, in order."""
