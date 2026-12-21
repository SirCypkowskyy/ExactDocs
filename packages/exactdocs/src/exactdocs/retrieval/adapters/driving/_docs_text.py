"""Plain text for documentation and library results, independent of transport framing."""

from collections.abc import Sequence

from exactdocs.retrieval.constants._queries import POINTER_TEXT, RULES_HEADING, SECTION_SEPARATOR
from exactdocs.retrieval.dtos import DocSectionOut, LibraryMatchOut, QueryDocsResult


def one_line(text: str) -> str:
    """One line, so untrusted text cannot start a field of its own in the payload.

    Args:
        text: Untrusted text.

    Returns:
        The text with every run of whitespace, line breaks included, made one space.
    """
    return " ".join(text.split())


def format_libraries(matches: Sequence[LibraryMatchOut]) -> str:
    """Format the ranked library listing for resolve-library-id.

    Args:
        matches: Matches in relevance order.

    Returns:
        The complete listing or the no-match message.
    """
    if not matches:
        return "No libraries found matching the provided name."
    return "Available Libraries:\n\n" + "\n----------\n".join(format_library(m) for m in matches)


def format_library(match: LibraryMatchOut) -> str:
    """One library in context7's list format (title, ID, description, versions, source).

    Title and description are untrusted repository text, flattened to one line each.

    Args:
        match: The library.

    Returns:
        Its entry, one field per line.
    """
    shown = ", ".join(one_line(v) for v in match.versions)
    if match.version_count > len(match.versions):
        shown += f" (and {match.version_count - len(match.versions)} more)"
    return "\n".join(
        [
            f"- Title: {one_line(match.title)}",
            f"- Context7-compatible library ID: {one_line(match.id)}",
            f"- Description: {one_line(match.description)}",
            f"- Default version: {one_line(match.default_version)}",
            f"- Articles: {match.articles}",
            f"- Chunks: {match.chunks}",
            f"- Versions: {shown}",
            f"- Source: {one_line(match.source_url)}",
        ]
    )


def format_section(section: DocSectionOut) -> str:
    """One chunk as a context7 documentation block: title, source, chunk ID, then the text.

    Title and source are untrusted repository text, flattened to one line each; the content is
    byte for byte what was stored. A block adds at most ``SECTION_FRAMING_CHARS`` to its parts.
    A pointer (``too_large``) has no text, only the instruction to read it with ``read_chunk``.

    Args:
        section: The chunk.

    Returns:
        The block.
    """
    body = POINTER_TEXT if section.too_large else section.content
    return (
        f"### {one_line(section.title)}\n\nSource: {one_line(section.source)}\n\n"
        f"Chunk: {one_line(section.chunk_id)}\n\n{body}"
    )


def format_rules(rules: Sequence[str]) -> str:
    """Render the library's rules as one block; each untrusted rule is flattened to one line.

    Adds at most ``RULES_FRAMING_CHARS`` plus ``RULE_FRAMING_CHARS`` per rule to the rules.

    Args:
        rules: The rules that fit the budget.

    Returns:
        The block, heading first.
    """
    return RULES_HEADING + "\n".join(f"- {one_line(rule)}" for rule in rules)


def format_docs(result: QueryDocsResult) -> str:
    """Build the ``query-docs`` payload: rules, sections best first, a line if some were left out.

    The rules are the library's (from its ``context7.json``). "No documentation found" is said
    only when nothing matched at all (the rules still come first then).

    Args:
        result: The answer.

    Returns:
        The documentation body shared by HTTP and MCP.
    """
    rules = [format_rules(result.rules)] if result.rules else []
    parts = [format_section(s) for s in result.sections]
    if result.omitted:
        parts.append(
            f"{result.omitted} more matching chunks did not fit the size budget; narrow the query."
        )
    if not parts:
        parts = [
            (
                f"No documentation found for {one_line(result.library)} "
                f"(version {one_line(result.version)}) matching the query."
            )
        ]
    return SECTION_SEPARATOR.join([*rules, *parts])
