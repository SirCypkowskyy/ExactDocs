"""The UI of ``view_search``, an MCP App (Prefab UI)."""

from typing import Any

from prefab_ui.app import PrefabApp
from prefab_ui.components import (
    Alert,
    AlertDescription,
    AlertTitle,
    Badge,
    Card,
    CardContent,
    CardDescription,
    CardHeader,
    CardTitle,
    Column,
    Heading,
    Link,
    Markdown,
    Muted,
    Row,
)

from exactdocs.retrieval.adapters.driving.mcp._text import format_retrieval
from exactdocs.retrieval.adapters.driving.mcp._untrusted_text import UntrustedText
from exactdocs.retrieval.constants._queries import (
    MORE_MATCHES,
    VIEW_SEARCH_TITLE,
)
from exactdocs.retrieval.dtos import (
    SearchDocsResult,
    SearchResultOut,
)
from exactdocs_kernel import NOTICE


def _result_title(result: SearchResultOut) -> str:
    """Name a result by its heading path, else by its article's path.

    Args:
        result: The result.

    Returns:
        The headings joined with ``>``, or the article's path before the first heading.
    """
    return " > ".join(result.heading_path) or result.article_path


def search_ui(app: PrefabApp) -> dict[str, Any]:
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


def search_app(query: str, result: SearchDocsResult) -> PrefabApp:
    """Build the UI of a search: notice, query and version, then a card per result, best first.

    Args:
        query: What was searched for.
        result: The search's results.

    Returns:
        The Prefab app; every repository value and the query sit in its state.
    """
    text = UntrustedText()
    with Column(gap=4) as view:
        with Alert(variant="warning"):
            AlertTitle("External documentation")
            AlertDescription(NOTICE)
        with Column(gap=1):
            Heading(text.ref(query), level=2)
            Muted(
                text.ref(
                    f"{len(result.results)} results · {result.library} · {result.version} · "
                    f"commit {result.commit_sha} · {format_retrieval(result.retrieval)}"
                )
            )
        if not result.results:
            Muted("No matches in this version.")
        if not result.coverage.complete:
            Muted(MORE_MATCHES)
        for found in result.results:
            _result_card(text, found)
    return PrefabApp(title=VIEW_SEARCH_TITLE, view=view, state=text.state)


def _result_card(text: UntrustedText, found: SearchResultOut) -> None:
    """Add one result's card to the component being built: where it is, its tags, its text.

    The chunk ID is shown too, as in the text fallback: a model that reads this UI follows up
    with ``read_chunk``.

    Args:
        text: The app's state, which takes every repository value.
        found: The result.
    """
    with Card():
        with CardHeader():
            CardTitle(text.ref(_result_title(found)))
            CardDescription(text.ref(found.article_path))
            Muted(text.ref(f"Chunk {found.chunk_id}"))
            with Row(gap=2, align="center", css_class="flex-wrap"):
                for tag in found.tags:
                    Badge(text.ref(tag), variant="secondary")
                if found.source_url:
                    Link("View source", href=text.ref(found.source_url))
        with CardContent():
            Markdown(text.ref(found.snippet))
