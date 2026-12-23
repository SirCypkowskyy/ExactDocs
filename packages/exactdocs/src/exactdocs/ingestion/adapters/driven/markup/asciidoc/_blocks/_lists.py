"""AsciiDoc lists as Markdown lists: bulleted, numbered, checklists, callouts and terms."""

from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._item import Item
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._lines import (
    closes,
    interrupts,
    is_term,
)
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._render import Render
from exactdocs.ingestion.adapters.driven.markup.asciidoc._inline import InlineWriter
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import prefixed
from exactdocs.ingestion.constants._asciidoc import (
    _BLOCK_ANCHOR,
    _BLOCK_ATTRIBUTES,
    _BLOCK_TITLE,
    _CALLOUT_ITEM,
    _CHECKBOX,
    _DELIMITER,
    _DESCRIPTION_ITEM,
    _LIST_ITEM,
)


def write_list(
    lines: list[str], i: int, depth: int, inline: InlineWriter, render: Render
) -> tuple[list[str], int]:
    """Write the list that starts at line ``i``, nested by marker.

    Args:
        lines: The lines.
        i: Where its first item is.
        depth: How deep in delimited blocks and lists this is.
        inline: Writes the items' text.
        render: Writes what is attached to an item as blocks.

    Returns:
        The list and the line after it.
    """
    root = Item(marker="")
    stack: list[Item] = []
    while i < len(lines):
        line = lines[i].rstrip()
        item = _item(line)
        if item is not None and stack and (item.marker == "<>") != (stack[0].marker == "<>"):
            break  # a callout list never mixes with another list
        if item is not None:
            _place(item, stack, root)
            i += 1
            continue
        if not stack:
            break
        current = stack[-1]
        if line == "+":
            start = i + 1
            end = _attached(lines, start)
            current.blocks.extend(render(lines[start:end], depth + 1))
            i = end
            continue
        if not line.strip():
            after = next((j for j in range(i, len(lines)) if lines[j].strip()), len(lines))
            following = _item(lines[after].rstrip()) if after < len(lines) else None
            if following is None or following.marker not in {s.marker for s in stack}:
                break  # after a blank line only a sibling of an open item goes on
            i = after
            continue
        if interrupts(line) or (_BLOCK_TITLE.match(line) and not current.text):
            break
        current.text.append(line.strip())
        i += 1
    return [_items(root.children, inline)], i


def _item(line: str) -> Item | None:
    """Read a list item's first line.

    Args:
        line: The line.

    Returns:
        The item, or None when the line starts none.
    """
    if (found := _LIST_ITEM.match(line)) is not None:
        marker = "1." if found[1][0].isdigit() else found[1]
        text = found[2]
        checked: bool | None = None
        if marker[0] in {"*", "-"} and (box := _CHECKBOX.match(text)):
            checked, text = box[1] != " ", text[box.end() :]
        return Item(marker=marker, text=[text], checked=checked)
    if (found := _CALLOUT_ITEM.match(line)) is not None:
        return Item(marker="<>", text=[found[2]])
    if is_term(line) and (found := _DESCRIPTION_ITEM.match(line)) is not None:
        return Item(marker=found[2], term=found[1].strip(), text=[found[3] or ""])
    return None


def _attached(lines: list[str], start: int) -> int:
    """Find the end of the block a ``+`` attaches to a list item.

    Args:
        lines: The lines.
        start: The line after the ``+``.

    Returns:
        The line after the block.
    """
    i = start
    while i < len(lines) and (
        _BLOCK_ATTRIBUTES.match(lines[i].rstrip())
        or _BLOCK_TITLE.match(lines[i].rstrip())
        or _BLOCK_ANCHOR.match(lines[i].rstrip())
    ):
        i += 1
    if i < len(lines) and _DELIMITER.match(opening := lines[i].rstrip()):
        end = next((j for j in range(i + 1, len(lines)) if closes(lines[j], opening)), None)
        return len(lines) if end is None else end + 1
    while i < len(lines) and lines[i].strip() and lines[i].rstrip() != "+":
        if _item(lines[i].rstrip()) is not None:
            break
        i += 1
    return i


def _items(items: list[Item], inline: InlineWriter) -> str:
    """Write sibling list items as a Markdown list.

    Args:
        items: The items.
        inline: Writes the items' text.

    Returns:
        The list.
    """
    written: list[str] = []
    for n, item in enumerate(items, 1):
        ordered = item.marker[0] in {".", "1", "<"}
        marker = f"{n}. " if ordered else "- "
        text = inline.text([x for x in item.text if x]) if any(item.text) else ""
        if item.term is not None:
            term = f"**{inline.write(item.term)}**"
            text = f"{term}: {text}" if text else term
        if item.checked is not None:
            text = f"[{'x' if item.checked else ' '}] {text}"
        parts = [text, *item.blocks]
        if item.children:
            parts.append(_items(item.children, inline))
        kept = [p for p in parts if p]
        content = "\n\n".join(kept) if item.blocks else "\n".join(kept)
        written.append(prefixed(content.strip("\n"), marker, " " * len(marker)))
    return ("\n\n" if any(item.blocks for item in items) else "\n").join(written)


def _place(item: Item, stack: list[Item], root: Item) -> None:
    """Put a list item in its list: a sibling of the open item with its marker, else nested.

    Args:
        item: The new item.
        stack: The open items, outermost first; changed in place.
        root: Holds the top-level items.
    """
    while stack and item.marker in {s.marker for s in stack}:
        if stack.pop().marker == item.marker:
            break
    (stack[-1] if stack else root).children.append(item)
    stack.append(item)
