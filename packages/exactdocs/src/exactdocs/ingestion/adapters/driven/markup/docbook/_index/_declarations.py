"""What one DOCTYPE, or one file of declarations, declares."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.ingestion.adapters.driven.markup.docbook._index._entity_file import EntityFile


@dataclass(frozen=True, slots=True, kw_only=True)
class Declarations:
    """The entities declared in one text, and the parameter entities it refers to."""

    entities: Mapping[str, str | EntityFile]
    """Each general entity's text, or its file."""
    parameters: Mapping[str, EntityFile | None]
    """Each parameter entity's file; None for one declared with its text, which is not read."""
    references: tuple[str, ...]
    """The parameter entities referred to (``%name;``), in order."""
