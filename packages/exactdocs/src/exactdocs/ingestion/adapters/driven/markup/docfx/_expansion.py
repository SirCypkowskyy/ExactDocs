"""The expansion of one article's DocFX includes (#1201)."""

import posixpath
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from urllib.parse import unquote

from exactdocs.ingestion.adapters.driven.markup._includes import include_path, repository_path
from exactdocs.ingestion.adapters.driven.markup._repeats import Repeats
from exactdocs.ingestion.adapters.driven.markup.docfx._code import CodeSpans
from exactdocs.ingestion.adapters.driven.markup.docfx._place import placed, rebased
from exactdocs.ingestion.constants import MAX_INCLUDES
from exactdocs.ingestion.constants._chunker import (
    BLOCK_PREFIX,
    DOCFX_INCLUDE,
    DOCFX_MARKER,
    DOCFX_ROOT,
)
from exactdocs.ingestion.constants._models import _FRONT_MATTER
from exactdocs.ingestion.models import IncludeRefused
from exactdocs.ingestion.models._articles._parsing._front_matter import load_front_matter
from exactdocs.ingestion.ports.driven import IncludedFiles


def front_matter_length(text: str) -> int:
    """Length of a text's front matter; a block that is no YAML mapping is text, as in an article.

    Args:
        text: A file's text.

    Returns:
        Its length in characters, or 0.
    """
    front = _FRONT_MATTER.match(text)
    if front is None:
        return 0
    try:
        loaded = load_front_matter(front["yaml"] or "")
    # Whatever YAML raises, the block is not front matter.
    except Exception:  # ruff: ignore[catch-exception-or-base-exception]
        return 0
    return front.end() if loaded is None or isinstance(loaded, dict) else 0


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- collects its notes
class Expansion:
    """The expansion of one article."""

    files: IncludedFiles
    """Reads the included files."""
    repeats: Repeats = field(default_factory=Repeats)
    """The includes that were not read, and why; what indents and longer links may still add."""
    refused: dict[str, IncludeRefused] = field(default_factory=dict)
    """The files that could not be read: none is tried twice, nor more than ``MAX_INCLUDES``."""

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
            before = text[text.rfind("\n", 0, match.start()) + 1 : match.start()]
            added = len(before) * included.count("\n") if BLOCK_PREFIX.fullmatch(before) else 0
            if not self.repeats.spend(added, "indented includes"):
                continue
            end = text.find("\n", match.end())
            after = text[match.end() : end if end >= 0 else len(text)]
            parts += [
                text[done : match.start()],
                placed(included, before, after),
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
        text = path if isinstance(path, IncludeRefused) else self._read(path)
        if isinstance(path, IncludeRefused) or isinstance(text, IncludeRefused):
            reason = text.reason if isinstance(text, IncludeRefused) else ""
            shown = match["target"] if isinstance(path, IncludeRefused) else path
            self.repeats.notes.append(f"include {shown}: {reason}")
            return None
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        body = self.expanded(text[front_matter_length(text) :].strip("\n").rstrip(), (*chain, path))
        return rebased(body, posixpath.dirname(path), folder, self.repeats)

    def _read(self, path: str) -> str | IncludeRefused:
        """Read a file, unless it or too many others could not be read.

        Args:
            path: Its repository path.

        Returns:
            Its text, or why it is not read.
        """
        if path in self.refused:
            return self.refused[path]
        if len(self.refused) >= MAX_INCLUDES:
            return IncludeRefused(reason=f"more than {MAX_INCLUDES} files could not be read")
        text = self.files.read(path)
        if isinstance(text, IncludeRefused):
            self.refused[path] = text
        return text
