"""An article as the ``view_article`` MCP App shows it, and its text fallback."""

from typing import Any

from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    Alert,
    AlertDescription,
    AlertTitle,
    Badge,
    Column,
    Heading,
    Link,
    Markdown,
    Muted,
    Row,
    Separator,
)

from exactdocs.catalog.adapters.driving.mcp._untrusted_text import UntrustedText
from exactdocs.catalog.constants import VIEW_ARTICLE_TITLE
from exactdocs.catalog.dtos import Article
from exactdocs_kernel import NOTICE


def _line(text: str) -> str:
    """One line, so untrusted text cannot start a field of its own in a text block.

    Args:
        text: Untrusted text.

    Returns:
        The text with every run of whitespace, line breaks included, made one space.
    """
    return " ".join(text.split())


def article_header(article: Article) -> str:
    """Name an article's version, commit and source, one field per line, for the text fallback.

    Args:
        article: The article.

    Returns:
        The block; every value is untrusted repository text flattened to one line.
    """
    return "\n".join(
        [
            f"- Title: {_line(article.title)}",
            f"- Library: {_line(article.library)}",
            f"- Version: {_line(article.ref)}",
            f"- Commit: {article.commit_sha}",
            f"- Path: {_line(article.path)}",
            f"- Tags: {', '.join(_line(tag) for tag in article.tags)}",
            f"- Source: {_line(article.source_url or '')}",
        ]
    )


def _notice() -> None:
    """Add the untrusted-content notice to the component being built, first."""
    with Alert(variant="warning"):
        AlertTitle("External documentation")
        AlertDescription(NOTICE)


def structured_ui(app: PrefabApp) -> dict[str, Any]:
    """The structured content of an MCP App tool: the notice, then the app's Prefab payload.

    A host with MCP Apps renders the Prefab keys (``$prefab``, ``view``, ``state``) and ignores
    ``notice``. A client that gives its model the structured content instead of the text blocks
    (pydantic-ai, #587) gets the payload, whose state holds every value of the text blocks, and
    reads the notice first. Prefab's own ``to_json`` serializes it as FastMCP would: the app calls
    no tool, so there is no tool reference for FastMCP to address.

    Args:
        app: The app.

    Returns:
        ``notice`` followed by the app's wire format.
    """
    return {"notice": NOTICE, **app.to_json()}


def article_app(article: Article) -> PrefabApp:
    """Build the UI of one article: notice, title, version, tags, source link, rendered Markdown.

    Args:
        article: The article.

    Returns:
        The Prefab app; every repository value sits in its state.
    """
    text = UntrustedText()
    with Column(gap=4) as view:
        _notice()
        with Column(gap=1):
            Heading(text.ref(article.title), level=1)
            Muted(text.ref(f"{article.library} · {article.ref} · {article.path}"))
            Muted(text.ref(f"commit {article.commit_sha}"))
        with Row(gap=2, align="center", css_class="flex-wrap"):
            for tag in article.tags:
                Badge(text.ref(tag), variant="secondary")
            if article.source_url:
                Link("View source", href=text.ref(article.source_url))
        Separator()
        Markdown(text.ref(article.content))
    return PrefabApp(title=VIEW_ARTICLE_TITLE, view=view, state=text.state)
