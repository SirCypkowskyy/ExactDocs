"""The text a section title shows."""

from collections.abc import Iterator

from docutils import nodes

from exactdocs.ingestion.adapters.driven.markup.restructuredtext._roles import role_shown


def _inline_leaves(node: nodes.Node) -> Iterator[nodes.Node]:
    """Yield the text-bearing leaves of inline content (a problematic node as one leaf).

    Args:
        node: An inline element.

    Yields:
        Text nodes, literals, problematic nodes and images, in order.
    """
    for child in node.children:
        if isinstance(child, nodes.system_message):
            continue
        if isinstance(child, nodes.Text | nodes.literal | nodes.problematic | nodes.image):
            yield child
        else:
            yield from _inline_leaves(child)


def title_text(node: nodes.Node) -> str:
    """The text a heading shows, as markdown-it will read it back (for its anchor).

    Args:
        node: The title.

    Returns:
        The text, stripped.
    """
    parts: list[str] = []
    for child in _inline_leaves(node):
        if isinstance(child, nodes.problematic):
            parts.append(role_shown(child) or child.astext())
        elif isinstance(child, nodes.image):
            parts.append(str(child.get("alt", "")))
        else:
            parts.append(child.astext().replace("\n", " "))
    return "".join(parts).strip()
