"""One conversion's view of the version's index."""

import html.entities
import posixpath
from dataclasses import dataclass, field
from urllib.parse import quote

from exactdocs.ingestion.adapters.driven.markup.docbook._index._entity_file import EntityFile
from exactdocs.ingestion.adapters.driven.markup.docbook._index._version import VersionIndex


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- keeps its answers
class Lookup:
    """Finds what other files define for one article, and keeps what the article takes from them."""

    path: str = ""
    """The article's path."""
    index: VersionIndex = field(default_factory=VersionIndex)
    """The version's index."""
    used: dict[str, None] = field(default_factory=dict)
    """What the article's text took from the index, in order: part of its key."""

    def entity(self, name: str) -> str | EntityFile | None:
        """Find an entity: as the article's DOCTYPE declares it, else a book's, else any other's.

        Args:
            name: The entity.

        Returns:
            Its text, its file, or None when no imported file declares it.
        """
        found = self.index.entities.files.get(self.path, {}).get(name)
        for declared in (self.index.books, self.index.entities):
            found = declared.find(self.path, name) if found is None else found
        if isinstance(found, str):
            self.used.setdefault(f"entity {name}\0{found}")
        elif found is not None and f"{name};" in html.entities.html5:
            self.used.setdefault(f"entity {name}")  # a file's name, not HTML's character
        return found

    def reference(self, target: str) -> tuple[str, str]:
        """Find the element a cross reference names.

        Args:
            target: Its ``id``.

        Returns:
            What the reference shows (empty for an element without a title) and the link to its
            section; both empty when no imported file has it.
        """
        found = self.index.targets.find(self.path, target)
        if found is None:
            return "", ""
        file = ""
        if found.path != self.path:
            file = quote(posixpath.relpath(found.path, posixpath.dirname(self.path) or "."))
        return found.label, f"{file}#{found.anchor}" if found.anchor else file

    def words(self, target: str) -> str:
        """Find the text of the element an ``endterm`` names.

        Args:
            target: Its ``id``.

        Returns:
            Its words; empty when no imported file has it, or it is a block.
        """
        found = self.index.targets.find(self.path, target) if target else None
        return found.text if found else ""
