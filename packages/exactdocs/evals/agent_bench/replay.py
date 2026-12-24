"""Measure the shapes with no model: what a search hands over and what the answer costs (#733).

Two replays on the real server (``exactdocs serve --stdio`` over the imported golden corpus):

- **the scripted policy**, per question and shape: ``resolve-library-id`` with the project's
  name, ``search_docs`` with the question as the query at the question's version, then
  ``read_chunk`` on the results from the top until every part of the answer (the case's
  sections, or their alternatives) is in the context in full. A result a shape already showed
  whole needs no call. It is not an agent: it never rephrases and reads in order, so it measures
  the results' shape, not what a model would do with it;
- **the recorded searches**: every ``search_docs`` call the recorded run's agents made
  (``evals/results/agent.json``), asked again and rendered in each shape: the size of what the
  agents would have been handed for the calls they made, and how often the ``signal`` switch
  fires on questions the version answers and on those it does not.

Tokens are estimated as characters / ``CHARS_PER_TOKEN``. The estimated input adds up what every
model request of the scripted run would carry: the tool list, the shape's instructions and every
result so far.
"""

import contextlib
import importlib.metadata
import json
import statistics
import sys
from collections.abc import AsyncGenerator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from mcp.types import TextContent
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai.tools import ToolDefinition

from agent_bench import shapes
from agent_bench.harness import (
    READ_CHUNK,
    BenchDataset,
    BenchInfo,
    server_environment,
    shown,
)
from agent_bench.report import UNANSWERABLE, BenchReport, Spread, spread
from exactdocs.retrieval.constants import CHARS_PER_TOKEN
from exactdocs.retrieval.kinds import Detail
from fixture_repo import git
from retrieval_eval.dataset import Question, parts_of
from retrieval_eval.stats import DEFAULT as DEFAULT_STATS
from retrieval_eval.stats import PairedTest, StatsMethod, paired_mean

SEARCH: Final[str] = "search_docs"
"""The tool both replays search with."""
RESOLVE: Final[str] = "resolve-library-id"
"""The tool the scripted policy finds the library with."""
DEFAULT_LIMIT: Final[int] = 5
"""Results the scripted policy asks ``search_docs`` for: the tool's default."""
DEFAULT_SHAPES: Final[tuple[str, ...]] = (
    "json",
    "text",
    "passage1000",
    "full500",
    "full750",
    "full1000",
    "full2000",
    "text+nothing",
    "text+signal",
    "few",
    "brief",
    "few+brief",
    "hints",
    "full1000+few",
    "full1000+few+nothing",
)
"""The shapes measured when none is given; the first is the baseline of the paired tests."""
COMPARED: Final[tuple[str, ...]] = ("search_tokens", "calls", "result_tokens", "input_tokens")
"""The measures tested against the first shape, on the same questions."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ReplayRow(_Model):
    """One question under one shape, by the scripted policy."""

    shape: str
    """The shape."""
    case: str
    """The golden case."""
    kind: str
    """Its kind."""
    search_tokens: float
    """Tokens of the search's result."""
    weak: bool | None = None
    """The ``signal`` switch said the search found nothing good; ``None`` without the switch."""
    in_search: bool | None = None
    """The search's result held every part of the answer in full; ``None``: unanswerable."""
    section_share: float | None = None
    """The share of the answering sections' text the search's result showed, averaged over the
    answer's parts (0 for a part no result is from)."""
    reached: bool | None = None
    """Reading the results from the top put every part of the answer in the context."""
    calls: int | None = None
    """Tool calls up to that point; ``None`` when not reached."""
    result_tokens: float | None = None
    """Tokens of the tool results up to that point."""
    input_tokens: float | None = None
    """Estimated input tokens over the model requests up to that point."""


class ShapeCell(_Model):
    """One shape over the questions."""

    shape: str
    """The shape."""
    tools: int
    """Tools shown to the model."""
    tool_list_tokens: float
    """Tokens of the tool list one model request carries."""
    instructions_tokens: float
    """Tokens the shape adds to the agent's instructions."""
    search_tokens: Spread | None
    """Tokens of one search's result."""
    in_search: Spread | None
    """Share of the answerable questions whose search result held the whole answer."""
    section_share: Spread | None
    """Share of the answering sections' text the search's result showed."""
    reached: Spread | None
    """Share of the answerable questions whose answer the results led to."""
    calls: Spread | None
    """Tool calls to the answer, over the questions reached."""
    result_tokens: Spread | None
    """Tokens of the tool results to the answer, over the questions reached."""
    input_tokens: Spread | None
    """Estimated input tokens to the answer, over the questions reached."""
    weak_unanswerable: Spread | None
    """Share of the unanswerable questions whose search was signalled as weak."""
    weak_answerable: Spread | None
    """Share of the answerable questions whose search was signalled as weak."""
    versus: dict[str, PairedTest] = Field(default_factory=dict)
    """This shape against the first one on the same questions (``COMPARED``)."""


class RecordedCell(_Model):
    """One shape over the searches the recorded run's agents made."""

    shape: str
    """The shape."""
    searches: int
    """Searches asked again."""
    search_tokens: Spread | None
    """Tokens of one search's result."""
    per_question: Spread | None
    """Tokens of a question's searches together."""
    weak_unanswerable: float | None = None
    """Share of the unanswerable questions with a search signalled as weak."""
    weak_answerable: float | None = None
    """Share of the answerable questions with a search signalled as weak."""


class ReplayReport(_Model):
    """The replays' report."""

    started_at: str
    """When it ran."""
    exactdocs_version: str
    """The ExactDocs version."""
    git_commit: str
    """The repository commit."""
    cases: int
    """Questions replayed."""
    selection: str
    """How they were picked."""
    limit: int
    """Results the scripted policy asked for."""
    recorded_run: str = ""
    """When the recorded run whose searches were asked again started; empty without one."""
    cells: list[ShapeCell]
    """One per shape."""
    recorded: list[RecordedCell] = Field(default_factory=list)
    """One per shape, over the recorded searches."""
    rows: list[ReplayRow]
    """Every question under every shape."""
    statistics: StatsMethod = DEFAULT_STATS
    """How the intervals and tests were computed."""


class Server:
    """The ExactDocs server the replays call."""

    def __init__(self, client: Client[Any]) -> None:
        """Wrap a connected client.

        Args:
            client: The MCP client.
        """
        self._client = client

    async def __call__(self, name: str, args: dict[str, Any]) -> Any:  # ruff: ignore[any-type]
        """Call a tool.

        Args:
            name: The tool.
            args: Its arguments.

        Returns:
            Its structured content, or its text when it has none: what pydantic-ai hands the
            model's hook.
        """
        result = await self._client.call_tool(name, args)
        if result.structured_content is not None:
            return result.structured_content
        return "\n".join(b.text for b in result.content if isinstance(b, TextContent))

    async def tools(self) -> list[ToolDefinition]:
        """List the server's tools.

        Returns:
            Their definitions, by name.
        """
        return [
            ToolDefinition(
                name=tool.name,
                description=tool.description,
                parameters_json_schema=tool.input_schema,
            )
            for tool in sorted(await self._client.list_tools(), key=lambda t: t.name)
        ]


@contextlib.asynccontextmanager
async def serving(data_dir: Path, env: Mapping[str, str]) -> AsyncGenerator[Server]:
    """Run ``exactdocs serve --stdio`` on a data directory for the block.

    Args:
        data_dir: The imported data directory.
        env: The server's settings.

    Yields:
        The server.
    """
    command = Path(sys.executable).with_name("exactdocs")
    transport = StdioTransport(
        command=str(command), args=["serve", "--stdio"], env=server_environment(env, data_dir)
    )
    async with Client(transport) as client:
        yield Server(client)


async def searched(shape: shapes.Shape, server: shapes.Call, args: dict[str, Any]) -> shapes.Shaped:
    """Search, and render the result as a shape hands it to the model.

    Args:
        shape: The shape.
        server: Calls the server.
        args: ``search_docs``' arguments.

    Returns:
        The text and what each result showed; for the server's own results, its JSON and its
        snippets.
    """
    if shape.served:
        detail = Detail.DETAILED if args.get("detail") == Detail.DETAILED else Detail.CONCISE
        return await shapes.served_search(
            await server(SEARCH, args), server, detail, quiet=shape.quiet
        )
    raw = await server(SEARCH, args)
    if shape.results != shapes.JSON:
        return await shapes.search_text(
            shape, str(args.get("query", "")), raw, server, shape.budget
        )
    return shapes.Shaped(
        text=shown(raw),
        delivered=tuple(
            shapes.Delivered(
                chunk_id=hit["chunk_id"],
                article=hit["article_path"],
                heading_path=tuple(hit["heading_path"]),
                shown=len(hit["snippet"]),
                total=None,
            )
            for hit in raw.get("results", [])
        ),
    )


def holds(d: shapes.Delivered, content: str, part: set[tuple[str, tuple[str, ...]]]) -> bool:
    """Tell whether a result's chunk holds a section of one part of the answer.

    As the golden benchmarks match (``golden_run.held_match``): the chunk is the section, a finer
    cut of it, or a coarser cut that kept it inside its parent. The chunker's record of the last
    is not served over MCP, so a parent's chunk counts when its text has the section's heading.

    Args:
        d: The result.
        content: Its chunk's text.
        part: The sections that answer the part, as ``(article, heading path)``.

    Returns:
        True when it does.
    """
    for article, want in part:
        got = d.heading_path
        if d.article != article:
            continue
        if got == want or (want and got[: len(want)] == want):
            return True
        if want and got == want[: len(got)] and want[-1] in content:
            return True
    return False


def _tokens(text: str) -> float:
    """Estimate a text's tokens.

    Args:
        text: The text.

    Returns:
        Its characters / ``CHARS_PER_TOKEN``.
    """
    return len(text) / CHARS_PER_TOKEN


async def scripted(
    shape: shapes.Shape,
    server: shapes.Call,
    question: Question,
    info: BenchInfo,
    *,
    case: str,
    overhead: float,
    limit: int = DEFAULT_LIMIT,
) -> ReplayRow:
    """Run the scripted policy on one question under one shape.

    Args:
        shape: The shape.
        server: Calls the server.
        question: The question.
        info: Its case: the library and the sections that answer it.
        case: The case's name.
        overhead: Tokens every model request carries whatever was read: the tool list and the
            shape's instructions.
        limit: Results to ask ``search_docs`` for.

    Returns:
        What the search handed over and what reaching the answer took.
    """
    resolved = shown(await server(RESOLVE, {"libraryName": info.title, "query": question.query}))
    found = await searched(
        shape,
        server,
        {
            "library": info.library,
            "ref": question.version,
            "query": question.query,
            "limit": limit,
        },
    )
    row = ReplayRow(
        shape=shape.name,
        case=case,
        kind=info.kind,
        search_tokens=_tokens(found.text),
        weak=found.weak if shape.signal or shape.nothing else None,
    )
    if not info.hits:
        return row
    parts = [{(h.article, tuple(h.heading_path)) for h in part} for part in parts_of(info.hits)]
    texts = {str(c["chunk_id"]): str(c["content"]) for c in found.chunks}  # whole, in context

    def covered() -> bool:
        """Tell whether every part of the answer is in the context in full.

        Returns:
            True when each part has a section in a chunk read whole.
        """
        return all(
            any(d.chunk_id in texts and holds(d, texts[d.chunk_id], part) for d in found.delivered)
            for part in parts
        )

    in_search = covered()
    shares, results = [], [resolved, found.text]
    for part in parts:
        best = 0.0
        for d in found.delivered:
            content = (await server(READ_CHUNK, {"chunk_id": d.chunk_id}))["content"]
            if holds(d, content, part):
                best = max(best, min(d.shown / max(len(content), 1), 1.0))
        shares.append(best)
    for d in found.delivered:
        if covered():
            break
        if d.chunk_id not in texts:
            chunk = await server(READ_CHUNK, {"chunk_id": d.chunk_id})
            results.append(shapes.read_text(shape, chunk))
            texts[d.chunk_id] = chunk["content"]
    row = row.model_copy(
        update={
            "in_search": in_search,
            "section_share": statistics.fmean(shares),
            "reached": covered(),
        }
    )
    if not row.reached:
        return row
    sizes = [_tokens(text) for text in results]
    # Request k carries the results of the k - 1 calls before it; one more request answers.
    carried = sum(size * (len(sizes) - at) for at, size in enumerate(sizes))
    return row.model_copy(
        update={
            "calls": len(sizes),
            "result_tokens": sum(sizes),
            "input_tokens": overhead * (len(sizes) + 1) + carried,
        }
    )


def _spread(values: Sequence[float | bool | None]) -> Spread | None:
    """Summarize the values that were measured.

    Args:
        values: One per question; ``None`` where the measure does not apply.

    Returns:
        Their mean, interval, median and 95th percentile; ``None`` for none.
    """
    return spread([float(v) for v in values if v is not None], digits=3)


def cell_of(
    shape: shapes.Shape,
    tools: Sequence[ToolDefinition],
    rows: Sequence[ReplayRow],
    baseline: Sequence[ReplayRow],
    method: StatsMethod = DEFAULT_STATS,
) -> ShapeCell:
    """Aggregate one shape's rows, and test them against the baseline's.

    Args:
        shape: The shape.
        tools: The server's tools.
        rows: The shape's rows.
        baseline: The first shape's rows, in the same order.
        method: The seed, resamples, confidence and significance level.

    Returns:
        The cell.
    """
    listed = shapes.definitions(shape, tools)
    versus = {}
    if baseline is not rows:
        for name in COMPARED:
            both = [
                (float(a), float(b))
                for theirs, mine in zip(baseline, rows, strict=True)
                if (a := getattr(theirs, name)) is not None
                and (b := getattr(mine, name)) is not None
            ]
            if both and (test := paired_mean([a for a, _ in both], [b for _, b in both], method)):
                versus[name] = test
    answerable = [r for r in rows if r.kind != UNANSWERABLE]
    return ShapeCell(
        shape=shape.name,
        tools=len(listed),
        tool_list_tokens=shapes.list_chars(listed) / CHARS_PER_TOKEN,
        instructions_tokens=sum(_tokens(text) for text in shape.instructions),
        search_tokens=_spread([r.search_tokens for r in rows]),
        in_search=_spread([r.in_search for r in rows]),
        section_share=_spread([r.section_share for r in rows]),
        reached=_spread([r.reached for r in rows]),
        calls=_spread([r.calls for r in rows]),
        result_tokens=_spread([r.result_tokens for r in rows]),
        input_tokens=_spread([r.input_tokens for r in rows]),
        weak_unanswerable=_spread([r.weak for r in rows if r.kind == UNANSWERABLE]),
        weak_answerable=_spread([r.weak for r in answerable]),
        versus=versus,
    )


def _arguments(recorded: str) -> dict[str, Any] | None:
    """Read a recorded call's arguments.

    Args:
        recorded: The arguments as recorded: JSON, cut at 200 characters.

    Returns:
        The arguments the model gave a value; ``None`` when the record was cut.
    """
    try:
        return {key: value for key, value in json.loads(recorded).items() if value}
    except ValueError:
        return None


async def recorded_cell(
    shape: shapes.Shape, server: shapes.Call, recorded: BenchReport
) -> RecordedCell:
    """Ask the recorded run's ``exactdocs`` searches again and render them in a shape.

    A call whose recorded arguments were cut (over 200 characters) or that failed is left out.
    The refs are the ones the agents gave: one the server refuses today fails the replay.

    Args:
        shape: The shape.
        server: Calls the server.
        recorded: The recorded run.

    Returns:
        The sizes, and how often a question had a search signalled as weak.
    """
    sizes, per_question = [], []
    weak: dict[bool, list[bool]] = {True: [], False: []}
    for question in recorded.questions:
        own, flagged = [], False
        for call in question.tool_calls:
            if call.name != SEARCH or call.error:
                continue
            args = _arguments(call.args)
            if args is None:
                continue
            found = await searched(shape, server, args)
            own.append(_tokens(found.text))
            flagged = flagged or found.weak
        if own:
            sizes += own
            per_question.append(sum(own))
            weak[question.kind == UNANSWERABLE].append(flagged)
    return RecordedCell(
        shape=shape.name,
        searches=len(sizes),
        search_tokens=_spread(sizes),
        per_question=_spread(per_question),
        weak_unanswerable=statistics.fmean(weak[True]) if weak[True] else None,
        weak_answerable=statistics.fmean(weak[False]) if weak[False] else None,
    )


async def replay(
    dataset: BenchDataset,
    server: Server,
    names: Sequence[str],
    *,
    selection: str,
    limit: int = DEFAULT_LIMIT,
    recorded: BenchReport | None = None,
) -> ReplayReport:
    """Replay every question under every shape.

    Args:
        dataset: The benchmark's questions.
        server: The server over their corpus.
        names: The shapes; the first is the baseline of the paired tests.
        selection: How the questions were picked, for the report.
        limit: Results the scripted policy asks for.
        recorded: A recorded run whose ``exactdocs`` searches are asked again, if any.

    Returns:
        The report.
    """
    tools = await server.tools()
    rows: dict[str, list[ReplayRow]] = {}
    cells, again = [], []
    for name in names:
        shape = shapes.parse(name)
        listed = shapes.definitions(shape, tools)
        overhead = shapes.list_chars(listed) / CHARS_PER_TOKEN + sum(
            _tokens(text) for text in shape.instructions
        )
        rows[name] = [
            await scripted(
                shape,
                server,
                case.inputs,
                case.metadata,
                case=case.name or "",
                overhead=overhead,
                limit=limit,
            )
            for case in dataset.cases
            if case.metadata is not None
        ]
        cells.append(cell_of(shape, tools, rows[name], rows[names[0]]))
        if recorded is not None:
            exactdocs = recorded.model_copy(
                update={"questions": [q for q in recorded.questions if q.arm == "exactdocs"]}
            )
            again.append(await recorded_cell(shape, server, exactdocs))
    return ReplayReport(
        started_at=datetime.now(UTC).isoformat(timespec="seconds"),
        exactdocs_version=importlib.metadata.version("exactdocs"),
        git_commit=git("rev-parse", "HEAD", cwd=Path(__file__).parent, check=False),
        cases=len(dataset.cases),
        selection=selection,
        limit=limit,
        recorded_run=recorded.meta.started_at if recorded else "",
        cells=cells,
        recorded=again,
        rows=[row for name in names for row in rows[name]],
    )


def _mean(value: Spread | None, digits: int = 0, scale: float = 1.0, unit: str = "") -> str:
    """Show a mean with its interval.

    Args:
        value: The spread, or ``None``.
        digits: Decimals.
        scale: What the mean is multiplied by (100 for a share).
        unit: Appended to the mean.

    Returns:
        E.g. ``1,234 [1,100, 1,400]``, or ``n/a``.
    """
    if value is None:
        return "n/a"
    shown_ = f"{value.mean * scale:,.{digits}f}{unit}"
    if value.interval is None:
        return shown_
    low, high = value.interval.low * scale, value.interval.high * scale
    return f"{shown_} [{low:,.{digits}f}, {high:,.{digits}f}]"


def _versus(test: PairedTest | None, digits: int = 0) -> str:
    """Show a paired difference; bold when significant.

    Args:
        test: The test, or ``None``.
        digits: Decimals.

    Returns:
        E.g. ``**-1,234** [-1,400, -1,100]; p 0.0001``, or ``n/a``.
    """
    if test is None:
        return "n/a"
    shown_ = f"{test.difference:+,.{digits}f}"
    shown_ = f"**{shown_}**" if test.significant else shown_
    low, high = test.interval.low, test.interval.high
    return f"{shown_} [{low:+,.{digits}f}, {high:+,.{digits}f}]; p {test.p_value:.2g}"


def markdown(report: ReplayReport) -> str:
    """Render the replays for a person.

    Args:
        report: The report.

    Returns:
        Markdown: the tool list and one search per shape, what reaching the answer takes, the
        paired tests against the first shape, and the recorded searches.
    """
    first = report.cells[0].shape if report.cells else ""
    lines = [
        "# Result shapes, measured without a model",
        "",
        (
            f"{report.cases} golden questions ({report.selection}); ExactDocs "
            f"{report.exactdocs_version} at `{report.git_commit[:12]}`; the scripted policy asks "
            f"`search_docs` for {report.limit} results. Tokens are characters / "
            f"{CHARS_PER_TOKEN}. In brackets: the {report.statistics.confidence:.0%} interval."
        ),
        "",
        "## The tool list and one search",
        "",
        (
            "| Shape | Tools | Tool list tokens | Instructions tokens | Search result tokens "
            "| Answer whole in the search result | Answering sections' text shown "
            "| Weak-match signal, unanswerable | Weak-match signal, answerable |"
        ),
        "|---|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| `{c.shape}` | {c.tools} | {c.tool_list_tokens:,.0f} | {c.instructions_tokens:,.0f} "
        f"| {_mean(c.search_tokens)} | {_mean(c.in_search, 1, 100, ' %')} "
        f"| {_mean(c.section_share, 1, 100, ' %')} | {_mean(c.weak_unanswerable, 1, 100, ' %')} "
        f"| {_mean(c.weak_answerable, 1, 100, ' %')} |"
        for c in report.cells
    ]
    lines += [
        "",
        "## Reaching the answer with the scripted policy",
        "",
        ("| Shape | Answer reached | Tool calls | Tool-result tokens | Estimated input tokens |"),
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| `{c.shape}` | {_mean(c.reached, 1, 100, ' %')} | {_mean(c.calls, 2)} "
        f"| {_mean(c.result_tokens)} | {_mean(c.input_tokens)} |"
        for c in report.cells
    ]
    lines += [
        "",
        f"## Against `{first}`, on the same questions",
        "",
        (
            "The difference (this shape minus the first), its paired bootstrap interval and the "
            "p-value of a paired sign-flip permutation test. **Bold**: significant at "
            f"{report.statistics.alpha:.0%}."
        ),
        "",
        (
            "| Shape | Search result tokens | Tool calls | Tool-result tokens "
            "| Estimated input tokens |"
        ),
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| `{c.shape}` | {_versus(c.versus.get('search_tokens'))} "
        f"| {_versus(c.versus.get('calls'), 2)} | {_versus(c.versus.get('result_tokens'))} "
        f"| {_versus(c.versus.get('input_tokens'))} |"
        for c in report.cells[1:]
    ]
    if report.recorded:
        lines += [
            "",
            "## The recorded run's searches, asked again",
            "",
            (
                f"The `search_docs` calls the agents of the run started {report.recorded_run} "
                "made, with the arguments they gave, rendered in each shape."
            ),
            "",
            (
                "| Shape | Searches | Tokens per search | Search tokens per question "
                "| Questions with a weak-match signal, unanswerable | answerable |"
            ),
            "|---|---|---|---|---|---|",
        ]
        lines += [
            f"| `{r.shape}` | {r.searches} | {_mean(r.search_tokens)} | {_mean(r.per_question)} "
            f"| {_share(r.weak_unanswerable)} | {_share(r.weak_answerable)} |"
            for r in report.recorded
        ]
    return "\n".join(lines) + "\n"


def _share(value: float | None) -> str:
    """Show a share.

    Args:
        value: The share, or ``None``.

    Returns:
        ``12.5 %`` or ``n/a``.
    """
    return "n/a" if value is None else f"{value * 100:.1f} %"
