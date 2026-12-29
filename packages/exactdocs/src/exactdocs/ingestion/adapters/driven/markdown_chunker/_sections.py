"""Cut a body at its headings: levels, anchors, fences and open HTML tags."""

from markdown_it.token import Token

from exactdocs.ingestion import models
from exactdocs.ingestion.adapters.driven.markdown_chunker._section import Section
from exactdocs.ingestion.constants._chunker import (
    _ANCHOR_DROP,
    _ATTRIBUTE_ID,
    _ATTRIBUTE_LIST,
    _BLOCK_TAGS,
    _HTML_COMMENT,
    _HTML_TAG,
    _LANGUAGE,
)


def cut_sections(tokens: list[Token], line_count: int, skip: int) -> list[Section]:
    """Cut the body at every top-level heading; each section knows its full heading path.

    A top-level block inside an open MDX component or block HTML element (``_html_depth``) is
    not recorded as a block start, so no part is cut there. Tags count in HTML blocks and at the
    start of a line of a top-level paragraph (``_line_start_html``), not in running text. The
    count starts again at every top-level heading, which cuts there anyway, so a tag never closed
    only keeps the rest of its own section whole.

    Args:
        tokens: The body's markdown-it tokens.
        line_count: How many lines the body has.
        skip: Lines of malformed front matter at the start, where no heading or fence counts.

    Returns:
        The text before the first heading (level 0), then one section per top-level heading.
    """
    sections = [Section(level=0, path=(), anchor="", start=0, end=line_count)]
    stack: list[tuple[int, str]] = []
    anchors: dict[str, int] = {}
    depth = 0  # MDX components and block HTML elements open at this point
    inside = _in_admonitions(tokens)  # tokens in an admonition
    for i, token in enumerate(tokens):
        models.check_time()
        if token.level == 0 and token.type == "heading_open":
            depth = 0
        opens = token.level == 0 and token.nesting >= 0 and token.type != "heading_open"
        if opens and not depth and token.map and token.map[0] >= skip:
            sections[-1].blocks.append(token.map[0])  # a top-level block (a heading: below)
        counted = token.map is not None and token.map[0] >= skip
        if counted and token.level == 0 and token.type == "html_block":
            depth = max(0, depth + _html_depth(token.content))
        elif counted and token.type == "inline" and _opens_top_paragraph(tokens[i - 1]):
            depth = max(0, depth + _html_depth(_line_start_html(token)))
        if token.type == "fence" and token.map and token.map[0] >= skip:
            if language := _fence_language(token.info):
                sections[-1].fences.append((token.map[0], language))
        # The web reader gives a heading in an admonition no anchor, so neither does the chunker.
        elif (
            token.type == "heading_open" and i not in inside and token.map and token.map[0] >= skip
        ):
            given = _attribute_id(tokens[i + 1])
            text = models.token_text(tokens[i + 1])
            anchor = _anchor(text, anchors) if given is None else given  # every heading takes one
            anchors.setdefault(anchor, 0)
            if token.level != 0:
                continue
            level = int(token.tag[1:])
            stack = [(lv, t) for lv, t in stack if lv < level] + [(level, text)]
            sections[-1].end = token.map[0]
            sections.append(
                Section(
                    level=level,
                    path=tuple(t for _, t in stack),
                    anchor=anchor,
                    start=token.map[0],
                    end=line_count,
                    blocks=[token.map[0]],
                )
            )
    return sections


def _in_admonitions(tokens: list[Token]) -> set[int]:
    """The indexes of the tokens inside an admonition (its own open and close tokens excluded).

    Args:
        tokens: The body's markdown-it tokens.

    Returns:
        Their indexes.
    """
    inside, found = 0, set()
    for i, token in enumerate(tokens):
        if token.type in {"admonition_open", "admonition_close"}:
            inside += token.nesting
        elif inside:
            found.add(i)
    return found


def _fence_language(info: str) -> str | None:
    """The language a fence's info string names: the bare name in its first word.

    An info string of only blanks (```` ``` ```` then spaces or tabs) names none, like a missing
    one (#430).

    Args:
        info: The fence's info string, as markdown-it gives it.

    Returns:
        The language, or None.
    """
    first = next(iter(info.split(maxsplit=1)), "")
    match = _LANGUAGE.search(first)
    return match[0] if match else None


def _opens_top_paragraph(token: Token) -> bool:
    """Tell whether ``token`` opens a top-level paragraph (not one in a list or a quote).

    Args:
        token: The token before an inline one.

    Returns:
        True for a ``paragraph_open`` at level 0.
    """
    return token.type == "paragraph_open" and token.level == 0


def _line_start_html(inline: Token) -> str:
    """The inline HTML of the lines of a paragraph that start with a tag.

    Such a tag could not start an HTML block (``</TabItem>`` right after a paragraph line). A
    tag in running text (``returns Promise<Response>``, ``wrap it in <Note> tags``) is prose, not
    a component, and does not count; a line that starts with one counts whole, so ``<Kbd>C</Kbd>``
    opens nothing.

    Args:
        inline: A paragraph's inline token.

    Returns:
        The tags of those lines, joined.
    """
    html: list[str] = []
    counts = at_start = True
    for child in inline.children or ():
        if child.type in {"softbreak", "hardbreak"}:
            at_start = True
            continue
        if at_start:
            counts, at_start = child.type == "html_inline", False
        if counts and child.type == "html_inline":
            html.append(child.content)
    return "".join(html)


def _html_depth(html: str) -> int:
    """Count the MDX components and block HTML elements ``html`` opens, less those it closes.

    A JSX component (capitalised name) or a tag of ``_BLOCK_TAGS`` counts; a self-closing tag
    (``<Tab />``) and every other tag (inline ones, or ``p`` whose end tag may be left out) do not.

    Args:
        html: The HTML of a block, or the inline HTML of a paragraph.

    Returns:
        Elements opened minus elements closed.
    """
    depth = 0
    closed = html.rfind("-->") + 3  # no comment ends after it, so none is looked for there
    for match in _HTML_TAG.finditer(_HTML_COMMENT.sub("", html[:closed]) + html[closed:]):
        closing, name, attributes = match.groups()
        if not (name[0].isupper() or name.lower() in _BLOCK_TAGS):
            continue
        if closing:
            depth -= 1
        elif not attributes.rstrip().endswith("/"):
            depth += 1
    return depth


def _attribute_id(inline: Token) -> str | None:
    """Cut a trailing attribute list (``{ #id .class }``) off the heading's text, if it has one.

    Only a list in the heading's last text counts: braces in a code span stay as they are.

    Args:
        inline: The heading's inline token; its last text child loses the list.

    Returns:
        The list's ``#id`` (the last one), or ``None`` without a list or an id in it.
    """
    last = (inline.children or [None])[-1]
    found = _ATTRIBUTE_LIST.search(last.content) if last and last.type == "text" else None
    if last is None or found is None:
        return None
    last.content = last.content[: found.start()]
    ids = _ATTRIBUTE_ID.findall(found[0])
    return ids[-1] if ids else None


def _anchor(text: str, used: dict[str, int]) -> str:
    """GitHub's slug (github-slugger): lower-case, no punctuation, dashes for spaces.

    A taken slug gets ``-1``, ``-2``... until it is unused, and every issued slug is remembered.

    Args:
        text: The heading's plain text.
        used: Slugs already issued in this article; the new one is added.

    Returns:
        The slug, unique within the article.
    """
    base = _ANCHOR_DROP.sub("", text.lower()).replace(" ", "-")
    slug, n = base, used.get(base, 0)
    while slug in used:
        n += 1
        slug = f"{base}-{n}"
    used[base], used[slug] = n, 0
    return slug
