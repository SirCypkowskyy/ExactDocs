"""The index of one version's DocBook files."""

from dataclasses import dataclass, field

from exactdocs.ingestion.adapters.driven.markup.docbook._index._entity_file import EntityFile
from exactdocs.ingestion.adapters.driven.markup.docbook._index._nearest import Nearest
from exactdocs.ingestion.adapters.driven.markup.docbook._index._target import Target


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionIndex:
    """What a version's DocBook files define for each other; empty for a file on its own."""

    paths: set[str] = field(default_factory=set)
    """The version's DocBook files."""
    entities: Nearest[str | EntityFile] = field(default_factory=Nearest)
    """Each entity's text, or its file, as every DOCTYPE declares them."""
    books: Nearest[str | EntityFile] = field(default_factory=Nearest)
    """Those a book or a set declares: its chapters mean them, whatever another chapter declares."""
    targets: Nearest[Target] = field(default_factory=Nearest)
    """Each element with an ``id``."""
    unread: dict[str, list[str]] = field(default_factory=dict)
    """The parameter entity files each DOCTYPE names that were not read, in words for users."""
    slow: set[str] = field(default_factory=set)
    """The files that ran out of time while they were indexed: no article links to them, and
    their conversion says why they are left out."""
