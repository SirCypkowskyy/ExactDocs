"""Inline content as Markdown."""

import re
from collections.abc import Callable
from typing import Any

from docutils import nodes

from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    code_span,
    escape,
    slug,
    wrapped,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._context import Context
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._roles import role_shown
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._titles import title_text
from exactdocs.ingestion.constants._restructuredtext import (
    _REF_ATTRIBUTE,
    _TITLED_ATTRIBUTE,
)


class InlineWriter:
    """Write inline content as Markdown: text, code, links, images."""

    def __init__(self, context: Context, document: nodes.document) -> None:
        """Prepare the writer: every section's anchor, as the chunker will compute it.

        Args:
            context: The conversion's context.
            document: The parsed document.
        """
        self._context = context
        self._anchors: dict[str, str] = {}
        self._titles: dict[str, str] = {}
        self._inline_writers: dict[type, Callable[[Any], str]] = {
            nodes.Text: self._text,
            nodes.literal: self._literal,
            nodes.title_reference: self._literal,
            nodes.math: self._literal,
            nodes.emphasis: self._emphasis,
            nodes.strong: self._emphasis,
            nodes.superscript: self._superscript,
            nodes.reference: self._reference,
            nodes.footnote_reference: self._bracketed,
            nodes.citation_reference: self._bracketed,
            nodes.image: self._inline_image,
            nodes.problematic: self._problematic,
            nodes.system_message: self._nothing,
            nodes.substitution_reference: self._nothing,
            nodes.Element: self._children,
        }
        used: dict[str, int] = {}
        for section in document.findall(nodes.section):
            title = section.next_node(nodes.title)
            text = title_text(title) if title is not None else ""
            anchor = slug(text, used)
            for key in (*section["names"], *section["ids"]):
                self._anchors.setdefault(key, anchor)
                self._titles.setdefault(key, text)

    def write(self, node: nodes.Node) -> str:
        """Write inline content as Markdown, with the writer its class (or nearest base) has.

        Args:
            node: A text element or inline node.

        Returns:
            The Markdown, on one line.
        """
        for kind in type(node).__mro__:
            if (write := self._inline_writers.get(kind)) is not None:
                return write(node)
        return escape(node.astext())

    def _children(self, node: nodes.Node) -> str:
        """Write an element's inline children.

        Args:
            node: The element.

        Returns:
            The Markdown.
        """
        return "".join(self.write(child) for child in node.children)

    def _text(self, node: nodes.Node) -> str:
        """Write text, escaped.

        Args:
            node: A text node.

        Returns:
            The Markdown.
        """
        return escape(node.astext())

    def _literal(self, node: nodes.Node) -> str:
        """Write inline code (a literal, a default-role reference, inline math).

        Args:
            node: The node.

        Returns:
            The code span.
        """
        return code_span(node.astext())

    def _emphasis(self, node: nodes.Node) -> str:
        """Write emphasis or strong emphasis.

        Args:
            node: The node.

        Returns:
            The Markdown.
        """
        return wrapped("**" if isinstance(node, nodes.strong) else "*", self._children(node))

    def _superscript(self, node: nodes.Node) -> str:
        """Write a superscript with a caret, so that 2 to the 32nd is not read as 232.

        Args:
            node: The superscript.

        Returns:
            The Markdown, in brackets after the caret when it is more than one word.
        """
        text = self._children(node)
        return f"^{text}" if text.isalnum() else f"^({text})"

    def _bracketed(self, node: nodes.Node) -> str:
        """Write a footnote or citation reference as ``[label]``.

        Args:
            node: The reference.

        Returns:
            The Markdown.
        """
        return f"\\[{escape(node.astext())}\\]"

    def _nothing(self, node: nodes.Node) -> str:
        """Write nothing for a message or an unresolved substitution.

        Args:
            node: The node.

        Returns:
            ''.
        """
        del node
        return ""

    def _reference(self, node: nodes.reference) -> str:
        """Write a link: a URL, a section of this article, or the text when it goes nowhere.

        Args:
            node: The reference.

        Returns:
            The Markdown.
        """
        if (label := node.get(_REF_ATTRIBUTE)) is not None:
            anchor = self._anchors.get(label)
            if anchor is None:
                return escape(node.astext())
            text = node.astext() if node.get(_TITLED_ATTRIBUTE) else self._titles[label]
            return self._link(node, escape(text), f"#{anchor}")
        text = self._children(node) or escape(node.get("refuri", ""))
        if uri := node.get("refuri"):
            target = f"<{uri}>" if re.search(r"[\s()<>]", uri) else uri
            return self._link(node, text, target)
        if (refid := node.get("refid")) in self._anchors:
            return self._link(node, text, f"#{self._anchors[refid]}")
        return text

    def _link(self, node: nodes.reference, text: str, target: str) -> str:
        """Write a link, or only the reference's own text once links pass the budget.

        Args:
            node: The reference.
            text: The link's text, as Markdown.
            target: Its target.

        Returns:
            The Markdown.
        """
        link = f"[{text}]({target})"
        return link if self._context.spend(len(link), "links") else escape(node.astext())

    def _inline_image(self, node: nodes.Node) -> str:
        """Write an image inside text (a substitution's image).

        Args:
            node: The image.

        Returns:
            The Markdown image.
        """
        return self.image(node) if isinstance(node, nodes.image) else ""

    def _problematic(self, node: nodes.Node) -> str:
        """Write markup docutils could not resolve: an unknown role's text as code, else as is.

        Args:
            node: The problematic markup.

        Returns:
            The Markdown.
        """
        if isinstance(node, nodes.problematic) and (shown := role_shown(node)) is not None:
            return code_span(shown)
        return escape(node.astext())

    def image(self, node: nodes.image) -> str:
        """Write an image, its path relative to the article (``/x``: from the source root).

        Args:
            node: The image.

        Returns:
            The Markdown image.
        """
        uri = str(node.get("uri", ""))
        if "://" not in uri and not uri.startswith("data:"):
            path = self._context.resolve(uri)
            uri = self._context.link(path) if path else uri
        alt = escape(str(node.get("alt", "")))
        target = f"<{uri}>" if re.search(r"[\s()<>]", uri) else uri
        return f"![{alt}]({target})"
