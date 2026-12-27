"""Replaces DocFX's ``[!INCLUDE [title](path)]`` by the text of the file it names (#1201)."""

import posixpath
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from urllib.parse import unquote

from exactdocs.ingestion.adapters.driven.markup._includes import include_path, repository_path
from exactdocs.ingestion.adapters.driven.markup._problems import markup_problem
from exactdocs.ingestion.adapters.driven.markup.docfx._code import CodeSpans
from exactdocs.ingestion.adapters.driven.markup.docfx._place import placed, rebased
from exactdocs.ingestion.constants._docfx import (
    DOCFX_INCLUDE,
    DOCFX_MARKER,
    DOCFX_ROOT,
    DOCFX_VERSION,
)
from exactdocs.ingestion.constants._models import _FRONT_MATTER
from exactdocs.ingestion.models import ExpandedSource, IncludeRefused
from exactdocs.ingestion.ports.driven import IncludedFiles


@dataclass(frozen=True, slots=True, kw_only=True)
class DocfxIncludes:
    """Implements ``IncludeExpander`` for DocFX's Markdown."""

    version: str = DOCFX_VERSION
    """See the port."""

    def expand(self, path: str, source: str, files: IncludedFiles) -> ExpandedSource | None:
        """Expand the includes of one article, nested ones too; see the port.

        Args:
            path: The article's repository path.
            source: Its text.
            files: Reads the files the includes name.

        Returns:
            The text with its includes expanded, or None when it has no directive.
        """
        if DOCFX_MARKER not in source.lower():
            return None
        front = _FRONT_MATTER.match(source)
        start = front.end() if front else 0
        run = _Expansion(files=files)
        body = run.expanded(source[start:], (path,))
        return ExpandedSource(
            text=source[:start] + body, problems=markup_problem("DocFX", run.notes)
        )


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- collects its notes
class _Expansion:
    """The expansion of one article."""

    files: IncludedFiles
    """Reads the included files."""
    notes: list[str] = field(default_factory=list)
    """The includes that were not read, and why."""

    def expanded(self, text: str, chain: Sequence[str]) -> str:
        """Expand the directives of one file's text; one that cannot be read stays as written.

        Args:
            text: The text, without front matter.
            chain: The article and the includes down to the file the text is from.

        Returns:
            The text.
        """
        if DOCFX_MARKER not in text.lower():
            return text
        code = CodeSpans.of(text)
        parts: list[str] = []
        done = 0
        for match in DOCFX_INCLUDE.finditer(text):
            if code.holds(match.start()):
                continue
            included = self._included(match, chain)
            if included is None:
                continue
            line = text.rfind("\n", 0, match.start()) + 1
            end = text.find("\n", match.end())
            after = text[match.end() : end if end >= 0 else len(text)]
            parts += [
                text[done : match.start()],
                placed(included, text[line : match.start()], after),
            ]
            done = match.end()
        return "".join([*parts, text[done:]])

    def _included(self, match: re.Match[str], chain: Sequence[str]) -> str | None:
        """Read the file a directive names, its own includes expanded and its links rebased.

        Args:
            match: The directive.
            chain: The article and the includes down to the file that holds the directive.

        Returns:
            Its text without front matter, or None (with a note) when it cannot be read.
        """
        folder = posixpath.dirname(chain[-1])
        written = unquote(match["target"])
        named = (
            "/" + written.removeprefix(DOCFX_ROOT) if written.startswith(DOCFX_ROOT) else written
        )
        path = include_path(repository_path(named, folder=folder), chain)
        text = path if isinstance(path, IncludeRefused) else self.files.read(path)
        if isinstance(path, IncludeRefused) or isinstance(text, IncludeRefused):
            reason = text.reason if isinstance(text, IncludeRefused) else ""
            shown = written if isinstance(path, IncludeRefused) else path
            self.notes.append(f"include {shown}: {reason}")
            return None
        text = text.replace("\r\n", "\n")
        front = _FRONT_MATTER.match(text)
        body = text[front.end() if front else 0 :].strip("\n").rstrip()
        return rebased(self.expanded(body, (*chain, path)), posixpath.dirname(path), folder)
