"""Eval-only shapes of what the model is shown of ExactDocs' tools and their results (#733, #734).

The server is not changed: a shape is applied by the harness, between ``exactdocs serve --stdio``
and the model, so a candidate change to the results, the tool list or the instructions can be
measured before it ships. A shape is named by its switches joined with ``+`` and given as the
``shape`` key of a retrieval configuration (``--retrieval full:mode=bm25,shape=full1000+few``):

- ``text``: search results and chunks as compact text, snippets as the server cuts them: no null
  fields, highlight offsets, repeated commit SHAs or source URLs;
- ``passage<N>``: text, each result carrying the passage of its chunk around the match, the
  results sharing a budget of N tokens (default ``PASSAGE_BUDGET``), best chunk first;
- ``full<N>``: text, the results carrying their chunks whole, best first, until N tokens
  (default ``FULL_BUDGET``) are filled; what does not fit is listed without its text;
- ``served``: ``search_docs`` as the server sends its text (#748), the notice then the whole
  chunks within the server's budget, and ``read_chunk`` as the notice then the chunk: what a
  client that hands its model the text blocks shows it. pydantic-ai hands its model the
  structured content instead, so the harness renders the text with the server's own function.
  It takes no budget and goes with ``few``, ``brief``, ``hints`` and ``quiet`` only;
- ``quiet``: ``served`` without the weak-match signal (#747): the control that tells what the
  signal changes;
- ``detail``: ``search_docs`` takes ``detail`` (``concise`` or ``detailed``, ``DETAILED`` times the
  budget) instead of a number of tokens; needs ``passage`` or ``full``;
- ``nothing``: a search with no result says that this version may not cover the question, and
  what to do; needs a text shape;
- ``signal``: ``nothing``, and a search none of whose results holds some word of the query says
  which word; needs a text shape;
- ``few``: only ``FEW_TOOLS`` are shown;
- ``brief``: one-sentence tool descriptions and only the arguments the recorded agents used;
- ``hints``: the agent's instructions end with ``USAGE``, a candidate for the server's
  instructions: when to search, and with which words.

Tokens are estimated as characters / ``CHARS_PER_TOKEN``, as everywhere in the benchmarks.
"""

import json
import re
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final

from pydantic_ai import RunContext
from pydantic_ai.mcp import CallToolFunc, ProcessToolCallback, ToolResult
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import AbstractToolset

from agent_bench import harness
from agent_bench.harness import READ_CHUNK, SEARCHES, Recorder, record_tool_call
from exactdocs.retrieval.adapters.driving.mcp import format_search, search_packing
from exactdocs.retrieval.constants import CHARS_PER_TOKEN
from exactdocs.retrieval.dtos import (
    RankedChunkOut,
    SearchDocsResult,
    SearchDocsTextResult,
    SearchResultOut,
)
from exactdocs.retrieval.kinds import Detail
from exactdocs.retrieval.models import Packed
from exactdocs.retrieval.use_cases import text_budget

JSON: Final[str] = "json"
"""The results as the server returns them: its structured content."""
TEXT: Final[str] = "text"
"""Compact text, the server's snippets."""
PASSAGE: Final[str] = "passage"
"""Compact text, the passage of each chunk around the match."""
FULL: Final[str] = "full"
"""Compact text, whole chunks up to the budget."""
SERVED: Final[str] = "served"
"""The switch of the server's own text blocks (#748)."""
SEARCH_DOCS: Final[str] = "search_docs"
"""The one search whose text ``served`` renders: ``search_all_docs``' text is its JSON."""
PASSAGE_BUDGET: Final[int] = 1000
"""Tokens of chunk text a ``passage`` search carries when the shape names no number."""
FULL_BUDGET: Final[int] = 2000
"""Tokens of chunk text a ``full`` search carries when the shape names no number."""
DETAILED: Final[int] = 3
"""How many times the budget a search asked for ``detail: detailed`` gets."""
FEW_TOOLS: Final[tuple[str, ...]] = (
    "resolve-library-id",
    "search_docs",
    "read_chunk",
    "read_article",
)
"""The tools of the ``few`` switch: 467 of the 509 tool calls of the recorded run's two agents
(92%) were to these four (docs/benchmark/agent/result-shapes.md)."""
RESULTS: Final[re.Pattern[str]] = re.compile(rf"({TEXT}|{PASSAGE}|{FULL})(\d*)")
"""A switch that sets the results' form, with its budget."""
WORD: Final[re.Pattern[str]] = re.compile(r"[A-Za-z_][\w.]{3,}")
"""A word of a query the ``signal`` switch looks for in the results: four characters or more."""
COMMON: Final[frozenset[str]] = frozenset(
    [
        "about",
        "after",
        "also",
        "before",
        "between",
        "does",
        "from",
        "have",
        "into",
        "make",
        "must",
        "only",
        "should",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "what",
        "when",
        "where",
        "which",
        "while",
        "will",
        "with",
        "without",
        "would",
        "your",
        "still",
        "need",
        "want",
        "using",
        "used",
        "change",
        "changed",
        "work",
        "works",
    ]
)
"""Words of a question that say nothing about its subject: never reported as missing."""
NOTHING: Final[str] = (
    "No section of this version matches. Search once more with other words or an exact "
    "identifier. If that finds nothing either, this version's documentation does not cover it: "
    "say so, and do not answer from memory or from another version."
)
"""What a search with no result says under ``signal``."""
WEAK: Final[str] = (
    "Weak match: no result contains {terms}. If the question is about that, search for it alone; "
    "if that finds nothing, this version's documentation does not cover it: say so, and do not "
    "answer from memory or from another version."
)
"""What a search says under ``signal`` when none of its results holds some word of the query."""
USAGE: Final[str] = """\
ExactDocs serves the documentation of libraries at exact versions, verbatim from their \
repositories.

When to use it: before you write, review or explain code that calls a library it has, and for \
any question about a library's API, options, defaults, errors or what changed between versions. \
Use it even when you think you know the answer: what you remember is often another version. \
Take the version from the project (its lockfile, package.json, pyproject.toml), not the newest.

How to search:
- Find the library ID with resolve-library-id, then call search_docs with `ref` set to the \
project's version. Without `ref` the default version answers, which may not be the project's.
- When you have an identifier or an error message (a function, class, option, hook, \
environment variable, the text of the error), search for exactly that, alone: `search_docs` \
matches words, and the exact name is the strongest one.
- Otherwise search with the few words the documentation would use for the thing, not a whole \
sentence. One concept per search.
- If the results do not hold the answer, search again with other words or a narrower \
identifier before reading whole articles.
- read_chunk reads one section; read_article reads a whole article and can be very long.

If the documentation of that version does not cover the question, say so. Do not fill the gap \
from memory or from another version."""
"""A candidate for the server's instructions (#733): when to use the server, and how to search
by identifier and by question. Under Claude Code's 4,096-character limit for instructions. An
eval constant: the shipped instructions are in ``bootstrap/mcp.py``."""
BRIEF: Final[dict[str, tuple[str, dict[str, str]]]] = {
    "resolve-library-id": (
        (
            "Find a library's ID by its name. Lists the matching libraries with their IDs and "
            "versions."
        ),
        {
            "libraryName": "The library's name, e.g. 'react'.",
            "query": "What you will look up; may be empty.",
        },
    ),
    "search_docs": (
        (
            "Search the documentation of one version of a library. Returns the best sections "
            "first, each with its chunk ID."
        ),
        {
            "library": "Library ID, e.g. '/facebook/react', or its name.",
            "query": "An exact identifier or error message when you have one; otherwise a few "
            "words the documentation would use.",
            "ref": "The version the project uses, e.g. 'v19.1'; the default version if empty.",
            "limit": "How many results, 1 to 50.",
        },
    ),
    "search_all_docs": (
        (
            "Search the default version of every library when you do not know which one "
            "documents something."
        ),
        {"query": "An identifier, an error message or a few words.", "limit": "How many results."},
    ),
    "read_chunk": (
        "Read one section in full by the chunk ID a search result gives.",
        {"chunk_id": "A chunk ID from a search result."},
    ),
    "read_article": (
        "Read a whole article by its path. Long: prefer read_chunk for one section.",
        {
            "library": "Library ID or name.",
            "path": "Article path from a search result.",
            "ref": "The version the project uses.",
        },
    ),
    "article_outline": (
        "List an article's headings, each with the chunk ID that reads it.",
        {
            "library": "Library ID or name.",
            "path": "Article path.",
            "ref": "The version the project uses.",
        },
    ),
    "list_libraries": ("List the libraries and their versions.", {"limit": "How many per page."}),
    "list_articles": (
        "List the articles of one version of a library.",
        {
            "library": "Library ID or name.",
            "ref": "The version the project uses.",
            "path_prefix": "Only this directory.",
        },
    ),
    "query-docs": (
        "Return whole sections of a library's documentation for a query, best first.",
        {
            "libraryId": "Library ID, with the version: '/owner/repo/v1.2.0'.",
            "query": "One concept.",
        },
    ),
    "view_article": (
        "Show an article to the user as UI.",
        {"library": "Library ID or name.", "path": "Article path.", "ref": "The version."},
    ),
    "view_search": (
        "Show search results to the user as UI.",
        {"library": "Library ID or name.", "query": "What to search for.", "ref": "The version."},
    ),
}
"""The ``brief`` switch: each tool's short description, and the arguments it keeps with theirs."""
DETAIL: Final[dict[str, Any]] = {
    "type": "string",
    "enum": ["concise", "detailed"],
    "default": "concise",
    "description": "How much text the results carry: 'concise' for the best sections, "
    "'detailed' for about three times as much.",
}
"""The ``detail`` argument the ``detail`` switch adds to the search tools."""

type Call = Callable[[str, dict[str, Any]], Awaitable[Any]]
"""Calls a tool on the server and returns its structured content: reads the chunks a shaped
search result carries."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Shape:
    """One shape: which switches are on."""

    name: str = ""
    """As given, e.g. ``full1000+few``; empty for the server's own results and tools."""
    results: str = JSON
    """The results' form: ``JSON``, ``TEXT``, ``PASSAGE`` or ``FULL``."""
    budget: int = 0
    """Tokens of chunk text one search carries (``PASSAGE``, ``FULL``)."""
    served: bool = False
    """``search_docs`` and ``read_chunk`` as the server sends their text (#748)."""
    quiet: bool = False
    """``served`` without the weak-match signal (#747)."""
    detail: bool = False
    """The search tools take ``detail``."""
    nothing: bool = False
    """A search with no result says so, with what to do."""
    signal: bool = False
    """``nothing``, and a search whose results lack a word of the query says which."""
    few: bool = False
    """Only ``FEW_TOOLS`` are shown."""
    brief: bool = False
    """Short descriptions and fewer arguments."""
    hints: bool = False
    """The agent's instructions end with ``USAGE``."""

    @property
    def instructions(self) -> tuple[str, ...]:
        """What the shape adds to the agent's instructions.

        Returns:
            ``USAGE`` under ``hints``, else nothing.
        """
        return (USAGE,) if self.hints else ()


def parse(name: str) -> Shape:
    """Read a shape from its switches.

    Args:
        name: Switches joined with ``+``, e.g. ``full1000+few+signal``; empty or ``json`` for
            the server's own results and tools.

    Returns:
        The shape.

    Raises:
        ValueError: An unknown switch, or one without the results' form it needs.
    """
    shape = Shape(name=name)
    for switch in filter(None, (s.strip() for s in name.split("+"))):
        if switch == JSON:
            continue
        if form := RESULTS.fullmatch(switch):
            default = {TEXT: 0, PASSAGE: PASSAGE_BUDGET, FULL: FULL_BUDGET}[form[1]]
            shape = replace(shape, results=form[1], budget=int(form[2] or default))
        elif switch in {SERVED, "quiet", "detail", "nothing", "signal", "few", "brief", "hints"}:
            shape = replace(shape, **{switch: True})
        else:
            message = (
                f"unknown shape switch {switch!r}; they are text, passage<N>, full<N>, served, "
                "quiet, detail, nothing, signal, few, brief and hints"
            )
            raise ValueError(message)
    if shape.detail and shape.results not in {PASSAGE, FULL}:
        message = f"shape {name!r}: detail needs passage or full"
        raise ValueError(message)
    if (shape.signal or shape.nothing) and shape.results == JSON:
        message = f"shape {name!r}: nothing and signal need text, passage or full"
        raise ValueError(message)
    if shape.quiet and not shape.served:
        message = f"shape {name!r}: quiet needs served"
        raise ValueError(message)
    if shape.served and shape.results != JSON:
        message = f"shape {name!r}: served is the server's own text, not {shape.results}"
        raise ValueError(message)
    return shape


# ------------------------------------------------------------------------------- the tool list


def definitions(shape: Shape, tools: Sequence[ToolDefinition]) -> list[ToolDefinition]:
    """The tool list as the model is shown it under a shape.

    Args:
        shape: The shape.
        tools: The server's tools.

    Returns:
        The tools the shape shows, with its descriptions and arguments.
    """
    listed = []
    for tool in tools:
        if shape.few and tool.name not in FEW_TOOLS:
            continue
        schema = dict(tool.parameters_json_schema)
        properties = dict(schema.get("properties", {}))
        description = tool.description
        if shape.brief and tool.name in BRIEF:
            description, kept = BRIEF[tool.name]
            properties = {
                name: {**_plain(properties[name]), "description": text}
                for name, text in kept.items()
                if name in properties
            }
            schema["required"] = [n for n in schema.get("required", []) if n in properties]
        if shape.detail and tool.name in SEARCHES:
            properties["detail"] = DETAIL
        schema["properties"] = properties
        listed.append(replace(tool, description=description, parameters_json_schema=schema))
    return listed


def _plain(argument: Mapping[str, Any]) -> dict[str, Any]:
    """An argument's schema without what the ``brief`` switch drops: its limits and default.

    Args:
        argument: The argument's JSON schema.

    Returns:
        Its type alone (the non-null one of an optional argument).
    """
    options = [o for o in argument.get("anyOf", []) if o.get("type") != "null"]
    kind = (options[0] if options else argument).get("type", "string")
    return {"type": kind}


def list_chars(tools: Sequence[ToolDefinition]) -> int:
    """The size of a tool list as a model request carries it.

    Args:
        tools: The tools.

    Returns:
        The characters of each tool's name, description and argument schema as compact JSON.
    """
    return sum(
        len(
            json.dumps(
                {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters_json_schema,
                },
                separators=(",", ":"),
            )
        )
        for tool in tools
    )


def shown(
    shape: Shape, toolsets: Sequence[AbstractToolset[Recorder]]
) -> list[AbstractToolset[Recorder]]:
    """Show the model a shape's tool list instead of the server's.

    Args:
        shape: The shape.
        toolsets: The arm's toolsets.

    Returns:
        The toolsets, their tool definitions prepared by ``definitions``; unchanged for a shape
        that leaves the tool list alone.
    """
    if not (shape.few or shape.brief or shape.detail):
        return list(toolsets)

    async def prepare(
        _ctx: RunContext[Recorder], tools: list[ToolDefinition]
    ) -> list[ToolDefinition]:
        """Prepare the tool list of one model request.

        Args:
            _ctx: The run.
            tools: The server's tools.

        Returns:
            The shape's.
        """
        return definitions(shape, tools)

    return [toolset.prepared(prepare) for toolset in toolsets]


# ------------------------------------------------------------------------------- the results


@dataclass(frozen=True, slots=True, kw_only=True)
class Delivered:
    """One result of a shaped search: what of its chunk the model was shown."""

    chunk_id: str
    """The chunk."""
    article: str
    """Its article's path."""
    heading_path: tuple[str, ...]
    """Its headings."""
    shown: int
    """Characters of the chunk's text shown."""
    total: int | None
    """Characters of the chunk; ``None`` when the shape did not read it (``TEXT``)."""

    @property
    def whole(self) -> bool:
        """Whether the result carried the whole chunk.

        Returns:
            True when nothing of the chunk was left out.
        """
        return self.total is not None and self.shown >= self.total


@dataclass(frozen=True, slots=True, kw_only=True)
class Shaped:
    """A search result as a shape hands it to the model."""

    text: str
    """The text."""
    delivered: tuple[Delivered, ...] = ()
    """Its results, in the order shown."""
    chunks: tuple[Mapping[str, Any], ...] = ()
    """The ``read_chunk`` results of the chunks shown whole: the agent read them."""
    weak: bool = False
    """The ``signal`` switch said the search found nothing good."""


def passage(content: str, snippet: str, cap: int) -> str:
    """Cut a chunk to the passage around a match.

    The passage is made of whole paragraphs: the one holding the match, then the ones after and
    before it, while they fit. A paragraph longer than the cap is cut around the match.

    Args:
        content: The chunk's text.
        snippet: The server's snippet: verbatim text of the chunk around the match.
        cap: The most characters to keep.

    Returns:
        The passage, verbatim text of the chunk; the whole chunk when it fits.
    """
    if len(content) <= cap:
        return content
    at = max(content.find(snippet.strip()), 0)
    spans, start = [], 0
    for block in content.split("\n\n"):
        spans.append((start, start + len(block)))
        start += len(block) + 2
    first = last = next(i for i, (a, b) in enumerate(spans) if a <= at <= b)
    if spans[first][1] - spans[first][0] > cap:
        begin = max(spans[first][0], at - cap // 4)
        return content[begin : begin + cap]
    grown = True
    while grown:
        grown = False
        for step in (1, -1):
            edge = last + 1 if step == 1 else first - 1
            if 0 <= edge < len(spans):
                low, high = min(first, edge), max(last, edge)
                if spans[high][1] - spans[low][0] <= cap:
                    first, last, grown = low, high, True
    return content[spans[first][0] : spans[last][1]]


def missing(query: str, text: str) -> list[str]:
    """The words of a query that a search's results do not contain.

    Args:
        query: The query.
        text: Everything the results show.

    Returns:
        The query's words of four characters or more that are neither common words nor in the
        text, ignoring case, in the query's order.
    """
    held = text.casefold()
    words = dict.fromkeys(w.casefold().strip(".") for w in WORD.findall(query))
    return [w for w in words if w not in COMMON and w not in held]


def _title(result: Mapping[str, Any]) -> str:
    """Where a result is, on one line.

    Args:
        result: A search result, or a chunk.

    Returns:
        ``<article> > <headings> [chunk <ID>, part <n> of <total>]``, with the library and
        version of a result that names them.
    """
    where = " > ".join([result["article_path"], *result["heading_path"]])
    part = f"part {result['position'] + 1} of {result['total']}"
    library = f", {result['library']} {result['version']}" if "library" in result else ""
    return " ".join(f"{where} [chunk {result['chunk_id']}, {part}{library}]".split())


def _head(shape: Shape, query: str, result: Mapping[str, Any], blocks: Sequence[str]) -> str:
    """The lines before a shaped search's results: the notice, what answered, and the signal.

    Args:
        shape: The shape.
        query: What was searched for.
        result: The search's structured content.
        blocks: The results as shown.

    Returns:
        The lines; under ``signal`` the last says when the search found nothing good.
    """
    where = f" from {result['library']} {result['version']}" if "library" in result else ""
    mode = result.get("retrieval", {}).get("mode")
    line = f"{len(blocks)} results{where} (mode {mode})."
    if blocks and not result.get("coverage", {}).get("complete", True):
        line += " More sections match: raise `limit` or narrow the query."
    lines = [line, *(f"Note: {note}" for note in result.get("notes", []))]
    if (shape.signal or shape.nothing) and not blocks:
        lines.append(NOTHING)
    elif shape.signal and (absent := missing(query, "\n".join(blocks))):
        lines.append(WEAK.format(terms=", ".join(f"`{t}`" for t in absent)))
    notice = [result["notice"]] if result.get("notice") else []
    return "\n\n".join([*notice, "\n".join(lines)])


def _body(shape: Shape, snippet: str, content: str, *, left: int, share: int, first: bool) -> str:
    """What a result shows of its chunk under ``PASSAGE`` or ``FULL``.

    Args:
        shape: The shape.
        snippet: The server's snippet.
        content: The chunk's text.
        left: Characters of the budget not used yet.
        share: Characters each result may take under ``PASSAGE``.
        first: The best result: under ``FULL`` it is cut to the budget instead of left out.

    Returns:
        The passage, the whole chunk, its start, or nothing.
    """
    if shape.results == PASSAGE:
        return passage(content, snippet, share)
    if len(content) <= left:
        return content
    return content[:left] if first else ""


async def search_text(
    shape: Shape,
    query: str,
    result: Mapping[str, Any],
    read: Call,
    budget: int,
) -> Shaped:
    """Render a search's structured result as a shape's text.

    Under ``PASSAGE`` and ``FULL`` the best chunk comes first, whatever its article's group, and
    the chunks are read from the server to fill the budget.

    Args:
        shape: The shape.
        query: What was searched for.
        result: ``search_docs``' or ``search_all_docs``' structured content.
        read: Reads a chunk on the server.
        budget: Tokens of chunk text the result may carry (``PASSAGE``, ``FULL``).

    Returns:
        The text, with what each result showed.
    """
    found = list(result.get("results", []))
    reads = shape.results in {PASSAGE, FULL}
    if reads:
        found.sort(key=lambda r: -r["score"])
    left = budget * CHARS_PER_TOKEN
    share = left // max(len(found), 1)
    blocks, delivered, chunks = [], [], []
    for rank, hit in enumerate(found, 1):
        body, total, note = hit["snippet"].strip(), None, ""
        if reads:
            chunk = await read(READ_CHUNK, {"chunk_id": hit["chunk_id"]})
            total = len(chunk["content"])
            body = _body(
                shape, hit["snippet"], chunk["content"], left=left, share=share, first=rank == 1
            )
            left -= len(body)
            if len(body) == total:
                chunks.append(chunk)
            elif body:
                note = f" ({len(body)} of {total} chars shown)"
            else:
                note = f" ({total} chars, not shown)"
        blocks.append(f"{rank}. {_title(hit)}{note}\n{body}".rstrip())
        delivered.append(
            Delivered(
                chunk_id=hit["chunk_id"],
                article=hit["article_path"],
                heading_path=tuple(hit["heading_path"]),
                shown=len(body),
                total=total,
            )
        )
    head = _head(shape, query, result, blocks)
    return Shaped(
        text="\n\n".join([head, *blocks]),
        delivered=tuple(delivered),
        chunks=tuple(chunks),
        weak=NOTHING in head or WEAK[:10] in head,
    )


async def served_search(
    result: Mapping[str, Any], read: Call, detail: Detail, *, quiet: bool = False
) -> Shaped:
    """Render a ``search_docs`` result as the server sends its text blocks (``served``).

    Args:
        result: Its structured content.
        read: Reads a chunk on the server: the structured content has no chunk text.
        detail: The call's ``detail``.
        quiet: Hide the weak-match signal (``quiet``).

    Returns:
        The notice and the server's text, with what each result showed.
    """
    found = SearchDocsResult.model_validate(result)
    if quiet:
        retrieval = found.retrieval.model_copy(update={"weak_match": None})
        found = found.model_copy(update={"retrieval": retrieval})
    reads = {
        hit.chunk_id: await read(READ_CHUNK, {"chunk_id": hit.chunk_id}) for hit in found.results
    }
    # shortcut: MCP gives neither the search's rank nor `group_by`, so score order stands in for
    # it: the same unless a reranker scored fewer results than were returned (`limit` over its
    # top N, 32 by default), when the scores mix two scales; a rank in the structured content
    # would make it exact.
    ranked = [
        RankedChunkOut(result=hit, content=reads[hit.chunk_id]["content"])
        for hit in sorted(found.results, key=lambda hit: -hit.score)
    ]
    # shortcut: the server's default budget, not an operator's (EXACTDOCS_QUERY_DOCS_TOKEN_BUDGET);
    # set one in a shape's env and this text is no longer the server's.
    searched = SearchDocsTextResult(
        found=found,
        ranked=ranked,
        token_budget=text_budget(detail, reranked=found.coverage.reranked > 0),
        whole_first=True,
    )
    notes = [f"Notes: {' '.join(found.notes)}"] if found.notes else []
    packed = search_packing(searched)
    return Shaped(
        text="\n\n".join([found.notice, format_search(searched), *notes]),
        delivered=tuple(
            _delivered(r.result, len(r.content) if what is Packed.WHOLE else 0, len(r.content))
            for r, what in zip(ranked, packed, strict=True)
        ),
        chunks=tuple(
            reads[r.result.chunk_id]
            for r, what in zip(ranked, packed, strict=True)
            if what is Packed.WHOLE
        ),
    )


def _delivered(hit: SearchResultOut, shown: int, total: int) -> Delivered:
    """What of a result's chunk the model was shown.

    Args:
        hit: The result.
        shown: Characters of its chunk shown.
        total: Characters of its chunk.

    Returns:
        The result, delivered.
    """
    return Delivered(
        chunk_id=hit.chunk_id,
        article=hit.article_path,
        heading_path=tuple(hit.heading_path),
        shown=shown,
        total=total,
    )


def chunk_text(chunk: Mapping[str, Any]) -> str:
    """Render a ``read_chunk`` result as text.

    Args:
        chunk: Its structured content.

    Returns:
        The notice, where the chunk is, its text, and the chunks before and after it.
    """
    around = [
        f"{label}: {chunk[key]}"
        for label, key in (("previous", "prev_chunk_id"), ("next", "next_chunk_id"))
        if chunk.get(key)
    ]
    notice = [chunk["notice"]] if chunk.get("notice") else []
    after = [" | ".join(around)] if around else []
    return "\n\n".join([*notice, _title(chunk), chunk["content"].strip(), *after])


def read_text(shape: Shape, chunk: Mapping[str, Any]) -> str:
    """A ``read_chunk`` result as a shape hands it to the model.

    Args:
        shape: The shape.
        chunk: Its structured content.

    Returns:
        The notice and the chunk under ``served``, its JSON for the server's own results, else
        ``chunk_text``.
    """
    if shape.served:
        return "\n\n".join([chunk["notice"], chunk["content"]])
    if shape.results == JSON:
        return harness.shown(dict(chunk))
    return chunk_text(chunk)


def budget_of(shape: Shape, detail: object) -> int:
    """The token budget of one search.

    Args:
        shape: The shape.
        detail: The call's ``detail`` argument, if the model gave one.

    Returns:
        The shape's budget, ``DETAILED`` times it for ``detailed``.
    """
    return shape.budget * (DETAILED if detail == Detail.DETAILED else 1)


def hook(shape: Shape) -> ProcessToolCallback:
    """The ``process_tool_call`` hook of the ``exactdocs`` arm under a shape.

    Args:
        shape: The shape.

    Returns:
        ``served_hook`` under ``served``; ``record_tool_call`` for the server's own results;
        else a hook that records the call, then hands the model the shape's text and records its
        size and the chunks shown whole.
    """
    if shape.served:

        async def served(
            ctx: RunContext[Recorder], call_tool: CallToolFunc, name: str, args: dict[str, Any]
        ) -> ToolResult:
            """``served_hook`` with the shape's ``quiet``.

            Args:
                ctx: The run.
                call_tool: Calls the tool on the server.
                name: The tool.
                args: The model's arguments.

            Returns:
                What ``served_hook`` returns.
            """
            return await served_hook(ctx, call_tool, name, args, quiet=shape.quiet)

        return served
    if shape.results == JSON:
        return record_tool_call

    async def shaped(
        ctx: RunContext[Recorder], call_tool: CallToolFunc, name: str, args: dict[str, Any]
    ) -> ToolResult:
        """Call the tool, record the call, and reshape a search's or a chunk's result.

        Args:
            ctx: The run; its deps are the run's ``Recorder``.
            call_tool: Calls the tool on the server.
            name: The tool.
            args: The model's arguments.

        Returns:
            The shape's text for a search or a chunk; any other result unchanged.
        """
        sent = {key: value for key, value in args.items() if key != "detail"}
        result = await record_tool_call(ctx, call_tool, name, sent)
        if not isinstance(result, dict):
            return result
        if name in SEARCHES:
            found = await search_text(
                shape,
                str(args.get("query", "")),
                result,
                call_tool,
                budget_of(shape, args.get("detail")),
            )
            await _take(ctx, found, call_tool)
            text = found.text
        elif name == READ_CHUNK:
            text = read_text(shape, result)
        else:
            return result
        return _recorded(ctx, text)

    return shaped


async def served_hook(
    ctx: RunContext[Recorder],
    call_tool: CallToolFunc,
    name: str,
    args: dict[str, Any],
    *,
    quiet: bool = False,
) -> ToolResult:
    """The ``process_tool_call`` hook of ``served``: the model reads what the server's text says.

    ``search_docs`` is handed to the model as ``served_search`` renders it, ``read_chunk`` as the
    notice and the chunk. Any other tool, ``search_all_docs`` included, is the server's own
    result: its text is its JSON.

    Args:
        ctx: The run; its deps are the run's ``Recorder``.
        call_tool: Calls the tool on the server.
        name: The tool.
        args: The model's arguments.
        quiet: Hide the weak-match signal (``quiet``).

    Returns:
        The text for ``search_docs`` and ``read_chunk``; any other result unchanged.
    """
    result = await record_tool_call(ctx, call_tool, name, args)
    if not isinstance(result, dict) or name not in {SEARCH_DOCS, READ_CHUNK}:
        return result
    if name == READ_CHUNK:
        return _recorded(ctx, "\n\n".join([result["notice"], result["content"]]))
    detail = Detail.DETAILED if args.get("detail") == Detail.DETAILED else Detail.CONCISE
    found = await served_search(result, call_tool, detail, quiet=quiet)
    await _take(ctx, found, call_tool)
    return _recorded(ctx, found.text)


async def _take(ctx: RunContext[Recorder], found: Shaped, call_tool: CallToolFunc) -> None:
    """Count the chunks a search showed whole as read.

    Args:
        ctx: The run.
        found: The search as the model was shown it.
        call_tool: Calls the tool on the server.
    """
    for chunk in found.chunks:
        await ctx.deps.take(READ_CHUNK, dict(chunk), call_tool)


def _recorded(ctx: RunContext[Recorder], text: str) -> str:
    """Record the size of what the model was handed for the last call.

    Args:
        ctx: The run.
        text: What the model was handed.

    Returns:
        The text.
    """
    ctx.deps.calls[-1] = ctx.deps.calls[-1].model_copy(update={"result_chars": len(text)})
    return text
