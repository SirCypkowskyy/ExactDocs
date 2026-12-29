"""The Markdown parsers articles are read with, and the includes Markdown leaves unexpanded."""

from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_core import StateCore
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token

from exactdocs.ingestion.constants import MAX_MARKUP_REASON
from exactdocs.ingestion.constants._chunker import _ADMONITION_MARKER, _CODE_INDENT
from exactdocs.ingestion.constants._models import _INLINE_PART, _MARKDOWN_INCLUDE
from exactdocs.ingestion.models._articles._parsing._time_limit import check_time


# markdown-it calls every block rule with ``silent`` positional.
def admonition_block(state: StateBlock, start: int, end: int, silent: bool) -> bool:  # ruff: ignore[boolean-annotated-positional-parameter]
    """Parse a MkDocs ``!!!`` admonition: its marker line, then the lines indented four more.

    The body ends at the first non-blank line indented less; it is parsed as nested blocks, so the
    admonition is one top-level block. Like a paragraph, it cannot interrupt one.

    Args:
        state: markdown-it's block state.
        start: The line that may open an admonition.
        end: One past the last line this rule may take.
        silent: Only tell whether one starts here.

    Returns:
        True when an admonition starts at ``start``.
    """
    marker = state.src[state.bMarks[start] + state.tShift[start] : state.eMarks[start]]
    code = state.sCount[start] - state.blkIndent >= _CODE_INDENT  # an indented code block
    if code or not _ADMONITION_MARKER.match(marker):
        return False
    if silent:
        return True
    indent, last = state.blkIndent + _CODE_INDENT, start
    for line in range(start + 1, end):
        if not state.isEmpty(line):
            if state.sCount[line] < indent:
                break
            last = line
    state.push("admonition_open", "div", 1).map = [start, last + 1]
    saved = state.blkIndent, state.lineMax
    state.blkIndent, state.lineMax = indent, last + 1
    state.md.block.tokenize(state, start + 1, last + 1)
    state.blkIndent, state.lineMax = saved
    state.push("admonition_close", "div", -1)
    state.line = last + 1
    return True


def _inline_in_parts(state: StateCore) -> None:
    """Parse each block's inline markup, a very long block in parts (``_INLINE_PART``).

    Replaces markdown-it's ``inline`` rule and gives the same tokens up to one part; in a longer
    block, markup that spans two parts stays text.

    Args:
        state: markdown-it's core state.
    """
    for token in state.tokens:
        if token.type == "inline":
            token.children = [
                child
                for part in _INLINE_PART.findall(token.content)
                for child in state.md.inline.parse(part, state.md, state.env, [])
            ]


def _block_in_time(state: StateBlock, start: int, end: int, silent: bool) -> bool:  # ruff: ignore[boolean-annotated-positional-parameter]
    """Match nothing: markdown-it tries the first block rule at every line, so look at the time.

    Args:
        state: markdown-it's block state.
        start: The line.
        end: One past the last line.
        silent: Only tell whether a block starts here.

    Returns:
        False.
    """
    del state, start, end, silent
    check_time()
    return False


def _inline_in_time(state: StateInline, silent: bool) -> bool:  # ruff: ignore[boolean-annotated-positional-parameter]
    """Match nothing: markdown-it tries this at every special character, so look at the time.

    Args:
        state: markdown-it's inline state.
        silent: Only tell whether markup starts here.

    Returns:
        False.
    """
    del state, silent
    check_time()
    return False


def commonmark_parser(
    *, tables: bool = False, admonitions: bool = False, inline: bool = True
) -> MarkdownIt:
    """Make a CommonMark parser that stops at the file's time limit (``time_limit``).

    Its time stays in proportion to the text, however long a line is. It may be shared between
    threads as long as it is not configured further: markdown-it builds its lists of rules at the
    first parse, and another thread could read one half built, so they are built here.

    Args:
        tables: Read pipe tables.
        admonitions: Read MkDocs admonitions (``admonition_block``).
        inline: Parse inline markup too, not only blocks.

    Returns:
        A new parser.
    """
    parser = MarkdownIt("commonmark")
    parser.core.ruler.at("inline", _inline_in_parts)
    if tables:
        parser.enable("table")
    if admonitions:
        parser.block.ruler.before("paragraph", "admonition", admonition_block)
    if not inline:
        parser.core.ruler.disable("inline")
    parser.block.ruler.before(
        "table",
        "time_limit",
        _block_in_time,
        {"alt": ["paragraph", "reference", "blockquote", "list"]},  # also where a block may end
    )
    parser.inline.ruler.after("text", "time_limit", _inline_in_time)
    for ruler in (parser.core.ruler, parser.block.ruler, parser.inline.ruler, parser.inline.ruler2):
        ruler.getRules()
    return parser


commonmark = commonmark_parser()


_include_markdown = commonmark_parser(admonitions=True)  # its body is prose, so includes count


def token_text(inline: Token) -> str:
    """Heading text without markup: ``The `x` *option*`` -> ``The x option``.

    Args:
        inline: The heading's inline token.

    Returns:
        The heading's text, stripped.
    """
    parts = []
    for child in inline.children or ():
        if child.type in {"text", "code_inline"} or (child.type == "image" and child.content):
            parts.append(child.content)
        elif child.type in {"softbreak", "hardbreak"}:
            parts.append(" ")
    return "".join(parts).strip()


def markdown_include_problems(body: str) -> tuple[str, ...]:
    """List the markdown-include targets left unexpanded in an article's prose.

    Fenced, indented and inline code are examples rather than include directives. A repeated
    target produces one problem, and each reason stays within the common markup-reason limit.

    Args:
        body: The article's Markdown body.

    Returns:
        One problem per distinct include target, in document order.
    """
    if "{!" not in body:
        return ()
    targets = dict.fromkeys(
        target
        for token in _include_markdown.parse(body)
        if token.type == "inline"
        for child in token.children or ()
        if child.type == "text"
        for match in _MARKDOWN_INCLUDE.finditer(child.content)
        if (target := match["target"].strip())
    )
    problems = []
    for target in targets:
        reason = f"unexpanded Markdown include: {target}"
        problems.append(
            reason if len(reason) <= MAX_MARKUP_REASON else reason[: MAX_MARKUP_REASON - 1] + "…"
        )
    return tuple(problems)
