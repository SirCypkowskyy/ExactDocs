"""The ``MarkupIndexer`` for DocBook XML (#1094, #863)."""

from collections.abc import Iterable
from xml.etree import ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - see parsed

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._index._lookup import Lookup
from exactdocs.ingestion.adapters.driven.markup.docbook._index._parameter_files import (
    ParameterFiles,
)
from exactdocs.ingestion.adapters.driven.markup.docbook._index._target import Target
from exactdocs.ingestion.adapters.driven.markup.docbook._index._version import VersionIndex
from exactdocs.ingestion.adapters.driven.markup.docbook._inline import is_block, plain
from exactdocs.ingestion.adapters.driven.markup.docbook._outline import outline, section_title
from exactdocs.ingestion.adapters.driven.markup.docbook._source import parsed, too_deep
from exactdocs.ingestion.adapters.driven.markup.docbook.converter import DocBookConverter
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import shown_text, slug
from exactdocs.ingestion.constants._markup import _DOCBOOK_SUFFIXES
from exactdocs.ingestion.errors import FileTooSlowError
from exactdocs.ingestion.models import NotThisMarkup, time_limit
from exactdocs.ingestion.ports import IncludedFiles


class DocBookIndexer:
    """The ``MarkupIndexer`` for DocBook XML: entities first, since titles may hold them."""

    @property
    def suffixes(self) -> tuple[str, ...]:
        """The file suffixes it reads: ``.sgml``, ``.xml``."""
        return _DOCBOOK_SUFFIXES

    def index(self, sources: Iterable[tuple[str, str]], files: IncludedFiles) -> DocBookConverter:
        """Index a version's DocBook files; see the ``MarkupIndexer`` port.

        Each file gets its own ``time_limit`` for its declarations and for its titles. One that
        runs out of time is left out from there on, and its conversion raises the error.

        Args:
            sources: Each file's path and text; read twice.
            files: Reads the parameter entity files their DOCTYPEs name.

        Returns:
            The converter that knows them all.
        """
        index = VersionIndex()
        parameters = ParameterFiles(files=files)
        for path, source in sources:
            index.paths.add(path)
            try:
                with time_limit():
                    root, parts, index.unread[path] = parameters.declared(path, source)
            except ET.ParseError:
                continue  # its conversion says so
            except FileTooSlowError:
                index.slow.add(path)
                continue
            index.entities.add(path, parts, 0)  # the texts are parts of the files read
            if root in {"book", "set"}:
                index.books.add(path, parts, 0)
        for path, source in sources:
            if path in index.slow:
                continue
            try:
                with time_limit():
                    found = self._outlined(path, source, index)
            except FileTooSlowError:
                index.slow.add(path)
                continue
            text = sum(len(t.label) + len(t.text) + len(t.anchor) for t in found.values())
            index.targets.add(path, [found], text)
        return DocBookConverter(index=index)

    def _outlined(self, path: str, source: str, index: VersionIndex) -> dict[str, Target]:
        """Collect what a cross reference can name in one file, its headings as converted.

        Args:
            path: The file's path.
            source: Its text.
            index: The index, its entities complete.

        Returns:
            The elements by ``id``; none for a file that is not converted to headings.
        """
        context = Context()
        try:
            root = parsed(source, context, Lookup(path=path, index=index))
            if isinstance(root, NotThisMarkup) or too_deep(root):
                return {}
            outline(root, context)
            return self._targets(path, root, context)
        except ET.ParseError, RecursionError:
            return {}

    def _targets(self, path: str, root: ET.Element, context: Context) -> dict[str, Target]:
        """Collect every element with an ``id`` and the heading it is under.

        Args:
            path: The file's path.
            root: Its root element.
            context: A context that holds the file's outline.

        Returns:
            The elements by ``id``, the first of an ``id`` that repeats.
        """
        used: dict[str, int] = {}
        # the headings are in document order, so each gets the anchor ``outline`` gave it
        anchors = {e: slug(shown_text(text), used) for e, (_, text) in context.headings.items()}
        found: dict[str, Target] = {}
        waiting = [(root, "")]
        while waiting:
            element, above = waiting.pop()
            anchor = anchors.get(element, above)
            name = element.get("id")
            if name and name not in found:
                words = "" if is_block(element, context) else plain(element)
                found[name] = Target(
                    path=path, anchor=anchor, label=self._label(element), text=words
                )
            waiting.extend((child, anchor) for child in reversed(element))
        return found

    @staticmethod
    def _label(element: ET.Element) -> str:
        """What a cross reference to an element shows: its author's label, a title or a term.

        Args:
            element: The element.

        Returns:
            The words, on one line; empty for an element with none of them.
        """
        if label := " ".join(element.get("xreflabel", "").split()):
            return label
        title = section_title(element)
        if title is None:
            title = next((c for c in element if c.tag in {"term", "glossterm"}), None)
        return "" if title is None else plain(title)
