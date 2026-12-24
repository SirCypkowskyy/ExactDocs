"""Inline markup as Markdown: emphasis, code, links, cross references, images and macros."""

import operator
import posixpath
import re
from collections.abc import Sequence

from exactdocs.ingestion.adapters.driven.markup._excerpts import replace_spans
from exactdocs.ingestion.adapters.driven.markup._includes import repository_path
from exactdocs.ingestion.adapters.driven.markup.asciidoc._attributes import attribute_list
from exactdocs.ingestion.adapters.driven.markup.asciidoc._context import Context
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    code_span,
    escape,
    link_target,
    wrapped,
)
from exactdocs.ingestion.constants._asciidoc import (
    _CURVED,
    _CURVED_QUOTES,
    _EMPHASIS,
    _ESCAPED_MARK,
    _HARD_BREAK,
    _HARD_BREAK_MARK,
    _INDEX_TERM,
    _INLINE_ANCHOR,
    _INLINE_IMAGE,
    _INLINE_MACRO,
    _MARKED,
    _MONOSPACE,
    _PASSTHROUGH,
    _PLACEHOLDER,
    _PLACEHOLDERS,
    _STRONG,
    _URL,
    _XREF,
    _XREF_PLACEHOLDER,
    ASCIIDOC_SUFFIXES,
)
from exactdocs.ingestion.constants._markup import _PARAGRAPH_START


class InlineWriter:
    """Writes inline markup as Markdown, and the cross references to the sections it is told of."""

    def __init__(self, context: Context) -> None:
        """Start writing an article.

        Args:
            context: The conversion's context.
        """
        self.imagesdir = ""
        self._context = context
        self._pieces: list[str] = []
        self._xrefs: list[tuple[str, str | None]] = []
        self._anchors: dict[str, str] = {}
        self._titles: dict[str, str] = {}

    def section(self, ids: set[str], anchor: str, title: str) -> None:
        """Take a section cross references may name; the first one with an ID keeps it.

        Args:
            ids: The section's IDs.
            anchor: Its heading's anchor.
            title: Its title, as plain text.
        """
        for found in ids:
            self._anchors.setdefault(found, anchor)
            self._titles.setdefault(found, title)

    def write(self, text: str) -> str:
        """Write inline AsciiDoc as Markdown on one line.

        Args:
            text: The text.

        Returns:
            The Markdown.
        """
        stash = self._stash
        text = replace_spans(_CURVED_QUOTES, lambda m: _CURVED[m[0][0]].format(m[1]), text)
        text = replace_spans(_MONOSPACE, lambda m: stash(code_span(self._unplussed(m[1]))), text)
        text = replace_spans(_PASSTHROUGH, lambda m: stash(escape(m[1])), text)
        text = _ESCAPED_MARK.sub(lambda m: stash(escape(m[1])), text)
        text = _INLINE_ANCHOR.sub("", text)
        text = replace_spans(_INDEX_TERM, operator.itemgetter(1), text)
        text = replace_spans(_INLINE_IMAGE, lambda m: stash(self.image(m[1], m[2])), text)
        text = replace_spans(_XREF, self._xref_mark, text)
        text = replace_spans(_URL, self._link, text)
        text = replace_spans(_INLINE_MACRO, self._inline_macro, text)
        text = replace_spans(_STRONG, lambda m: stash(wrapped("**", self.write(m[1]))), text)
        text = replace_spans(_EMPHASIS, lambda m: stash(wrapped("*", self.write(m[1]))), text)
        text = replace_spans(_MARKED, lambda m: stash(self.write(m[1])), text)
        written = escape(text)
        for _ in range(len(self._pieces) + 1):
            if "\x00" not in written:
                break
            written = _PLACEHOLDERS.sub(lambda m: self._pieces[int(m[1])], written)
        return written.strip()

    def text(self, lines: Sequence[str]) -> str:
        """Write a paragraph's lines as one Markdown paragraph (hard breaks kept).

        Args:
            lines: Its lines.

        Returns:
            The paragraph.
        """
        parts = [
            self.write(_HARD_BREAK.sub("", x)) + (_HARD_BREAK_MARK if _HARD_BREAK.search(x) else "")
            for x in lines
        ]
        text = " ".join(p.strip() for p in parts).strip().rstrip(_HARD_BREAK_MARK)
        text = text.replace(_HARD_BREAK_MARK + " ", "\\\n").replace(_HARD_BREAK_MARK, "")
        return "\n".join(f"\\{x}" if _PARAGRAPH_START.match(x) else x for x in text.split("\n"))

    def image(self, target: str, attributes: str) -> str:
        """Write an image, its path relative to the article (``imagesdir`` first).

        Args:
            target: The image's path or URL.
            attributes: Its attribute list (the alt text first).

        Returns:
            The Markdown image.
        """
        target = self._context.substitute(target.strip())
        positional, named = attribute_list(attributes)
        alt = named.get("alt") or (positional[0] if positional else "")
        if not alt:
            alt = re.sub(r"[-_]+", " ", posixpath.splitext(posixpath.basename(target))[0])
        uri = target
        if "://" not in target and not target.startswith(("data:", "/")):
            base = self._context.substitute(self.imagesdir)
            if not self._context.spend(len(base), "image folders"):
                return escape(alt)  # without its folder the path would name another image
            if "://" in base:
                uri = f"{base.rstrip('/')}/{target}"
            else:
                folder = self._context.folder
                path = repository_path(
                    posixpath.join(base, target) if base else target, folder=folder
                )
                uri = posixpath.relpath(path, folder or ".") if path else target
        return f"![{escape(alt)}]({link_target(uri)})"

    def reference(self, index: int) -> str:
        """Write a cross reference: to a section of this article, or to another file.

        Args:
            index: Which one, in the order the article makes them.

        Returns:
            The Markdown.
        """
        target, text = self._xrefs[index]  # ``id``, ``file.adoc``, ``file.adoc#id``, ``file#id``
        name, hashed, fragment = target.partition("#")
        if not hashed and not name.lower().endswith(ASCIIDOC_SUFFIXES):
            fragment, name = name, ""
        if not name:
            shown = self.write(text) if text else escape(self._titles.get(fragment, fragment))
            anchor = self._anchors.get(fragment)
            if not anchor:
                return shown
            link = f"[{shown}](#{anchor})"
            fits = self._context.spend(len(link), "cross references")
            return link if fits else escape(text or fragment)
        if not name.lower().endswith(ASCIIDOC_SUFFIXES):
            name += ASCIIDOC_SUFFIXES[0]
        path = repository_path(name, folder=self._context.folder)
        shown = self.write(text) if text else escape(fragment or posixpath.basename(name))
        if path is None:
            return shown
        return f"[{shown}]({link_target(posixpath.relpath(path, self._context.folder or '.'))})"

    def _stash(self, markdown: str) -> str:
        """Keep a piece already written as Markdown out of the rest of the inline pass.

        Args:
            markdown: The piece.

        Returns:
            Its placeholder.
        """
        self._pieces.append(markdown)
        return _PLACEHOLDER.format(len(self._pieces) - 1)

    def _xref_mark(self, match: re.Match[str]) -> str:
        """Hold a cross reference until every section's anchor is known.

        Args:
            match: The ``_XREF`` match.

        Returns:
            Its placeholder.
        """
        self._xrefs.append((match[1].strip(), match[2] or None))
        return self._stash(_XREF_PLACEHOLDER.format(len(self._xrefs) - 1))

    def _link(self, match: re.Match[str]) -> str:
        """Write a link: ``link:target[text]`` or a URL, with or without text.

        Args:
            match: The ``_URL`` match.

        Returns:
            A placeholder for the Markdown.
        """
        target = match[1]
        if match.lastindex == 1:  # without text
            if target.startswith("link:"):  # it needs its brackets
                return target
            cut = target[len(target.rstrip(".,;:!?)")) :]
            target = target.removesuffix(cut)
            return self._stash(f"<{target}>" if " " not in target else escape(target)) + cut
        text = match[2]
        positional, _ = attribute_list(text) if "=" in text else ([text], {})
        shown = (positional[0] if positional else "").rstrip("^")
        shown = self.write(shown) if shown else escape(target.removeprefix("mailto:"))
        return self._stash(f"[{shown}]({link_target(target)})")

    def _inline_macro(self, match: re.Match[str]) -> str:
        """Write a keyboard, button, menu or footnote macro; drop anchors and index terms.

        Args:
            match: The ``_INLINE_MACRO`` match.

        Returns:
            A placeholder for the Markdown ('' for what is not shown).
        """
        kind, target, content = match[1], match[2], match[3]
        if kind in {"kbd", "stem", "latexmath", "asciimath"}:
            written = code_span(content)
        elif kind in {"btn", "menu"}:
            items = [target, *(x.strip() for x in re.split(r"\s*>\s*", content) if x.strip())]
            written = f"**{escape(' > '.join(i for i in items if i))}**"
        elif kind in {"footnote", "footnoteref"}:
            note = content.split(",", 1)[-1] if kind == "footnoteref" else content
            written = f" ({self.write(note)})" if note.strip() else ""
        else:  # anchors and hidden index terms show nothing; indexterm2 its term
            written = escape(content) if kind == "indexterm2" else ""
        return self._stash(written) if written else ""

    @staticmethod
    def _unplussed(text: str) -> str:
        """The text of monospace written ``+literal+`` (its markup is not read).

        Args:
            text: The monospace text.

        Returns:
            It, without the plus signs.
        """
        if len(text) > 1 and text.startswith("+") and text.endswith("+"):
            return text[1:-1]
        return text
