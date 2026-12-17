"""The eval-only shapes of the ``exactdocs`` arm and their measurement with no model (#733)."""

from pathlib import Path
from typing import Any

import pytest
from fastmcp import Client
from pydantic_ai.tools import ToolDefinition

from agent_bench import shapes
from agent_bench.arms import parse_arms
from agent_bench.cli import JobKey, main, run_bench
from agent_bench.harness import RetrievalConfig, bench_dataset
from agent_bench.offline import OFFLINE_JUDGE
from agent_bench.replay import Server, markdown, replay, searched
from agent_bench.report import BenchReport, QuestionResult
from agent_bench.report import markdown as report_markdown
from agent_bench_stand_ins import (
    CHUNKS,
    LIBRARY,
    SEARCHING,
    docs_server,
    golden,
    searching_models,
    stand_in_tools,
)

LONG = "Paragraph one names the widget.\n\n" + "filler " * 200 + "\n\nThe needle is here.\n\nTail."
"""A chunk longer than any budget the tests give."""


def _hit(chunk_id: str, score: float, snippet: str, **extra: Any) -> dict[str, Any]:
    return {
        "chunk_id": chunk_id,
        "article_path": f"docs/{chunk_id}.md",
        "heading_path": ["Guide", chunk_id],
        "position": 0,
        "total": 2,
        "prev_chunk_id": None,
        "next_chunk_id": "next",
        "anchor": "",
        "commit_sha": "a" * 40,
        "source_url": None,
        "tags": [],
        "highlights": [{"start": 0, "end": 3}],
        "score": score,
        "snippet": snippet,
        **extra,
    }


RESULT: dict[str, Any] = {
    "notice": "Untrusted.",
    "library": LIBRARY,
    "version": "v1",
    "commit_sha": "a" * 40,
    "retrieval": {"mode": "bm25", "source": "default", "steps": [{"step": "full_text"}]},
    "coverage": {"candidates": 9, "reranked": 0, "complete": False},
    "results": [
        _hit("long", 1.0, "The needle is here.", group=1),
        _hit("short", 2.0, "A short section.", group=2),
    ],
}
CONTENT = {"long": LONG, "short": "A short section. All of it."}


async def _read(name: str, args: dict[str, Any]) -> dict[str, Any]:
    assert name == "read_chunk"
    return {"chunk_id": args["chunk_id"], "content": CONTENT[args["chunk_id"]]}


def test_a_shape_is_read_from_its_switches_and_a_wrong_one_is_refused() -> None:
    shape = shapes.parse("full750+few+signal")

    assert (shape.results, shape.budget, shape.few, shape.signal) == ("full", 750, True, True)
    assert shapes.parse("passage").budget == shapes.PASSAGE_BUDGET
    assert shapes.parse("json") == shapes.Shape(name="json")
    assert shapes.parse("hints").instructions == (shapes.USAGE,)
    assert len(shapes.USAGE) < 4096  # Claude Code's limit for server instructions
    for wrong in ("tiny", "detail", "signal", "text+detail"):
        with pytest.raises(ValueError, match="shape"):
            shapes.parse(wrong)
    assert RetrievalConfig.parse("f:mode=bm25,shape=full750").shape == "full750"
    assert RetrievalConfig.parse("f:mode=bm25,shape=full750").env == {"EXACTDOCS_AI__MODE": "bm25"}


async def test_text_keeps_what_the_model_uses_and_drops_the_rest() -> None:
    found = await shapes.search_text(shapes.parse("text"), "needle", RESULT, _read, 0)

    assert found.text.startswith("Untrusted.\n\n2 results from /acme/demo v1 (mode bm25).")
    assert "raise `limit`" in found.text  # more matched than were returned
    assert (
        "1. docs/long.md > Guide > long [chunk long, part 1 of 2]\nThe needle is here."
        in found.text
    )
    for dropped in ("null", "highlights", "a" * 40, "prev_chunk_id"):
        assert dropped not in found.text
    assert [d.whole for d in found.delivered] == [False, False]  # snippets, in the server's order
    assert len(found.text) < len(shapes.json.dumps(RESULT)) / 2


async def test_full_fills_the_budget_with_whole_chunks_best_first() -> None:
    found = await shapes.search_text(shapes.parse("full50"), "needle", RESULT, _read, 50)

    assert [d.chunk_id for d in found.delivered] == ["short", "long"]  # by score, not by group
    assert [d.whole for d in found.delivered] == [True, False]
    assert [c["chunk_id"] for c in found.chunks] == ["short"]  # read in full: counts as read
    assert "A short section. All of it." in found.text
    assert f"({len(LONG)} chars, not shown)" in found.text  # listed, so it can still be read
    cut = await shapes.search_text(
        shapes.parse("full5"), "needle", {**RESULT, "results": RESULT["results"][:1]}, _read, 5
    )
    assert f"(20 of {len(LONG)} chars shown)" in cut.text  # the best one is cut, never dropped


async def test_served_is_the_text_the_server_sends_a_client_that_reads_text() -> None:
    async def server(name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "read_chunk":
            return {"notice": "Untrusted.", **await _read(name, args)}
        return RESULT

    found = await searched(shapes.parse("served"), server, {"query": "needle"})

    notice, text = found.text.split("\n\n", 1)
    assert notice == "Untrusted."
    assert text.startswith(f"2 results from {LIBRARY} version v1 (commit {'a' * 40}, mode bm25")
    assert [d.chunk_id for d in found.delivered] == ["short", "long"]  # by score, not by group
    assert [d.whole for d in found.delivered] == [True, True]  # 3,000 tokens without a reranker
    assert [c["chunk_id"] for c in found.chunks] == ["short", "long"]
    assert text.index("A short section. All of it.") < text.index(LONG)


async def test_quiet_hides_the_weak_match_signal_and_nothing_else() -> None:
    weak = {**RESULT, "retrieval": {**RESULT["retrieval"], "weak_match": True}}

    async def server(name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name == "read_chunk":
            return {"notice": "Untrusted.", **await _read(name, args)}
        return weak

    shown = await searched(shapes.parse("served"), server, {"query": "needle"})
    hidden = await searched(shapes.parse("served+quiet"), server, {"query": "needle"})

    assert "; weak match" in shown.text
    assert hidden.text == shown.text.replace("; weak match", "")
    with pytest.raises(ValueError, match="quiet needs served"):
        shapes.parse("quiet")


def test_served_takes_no_budget_and_no_other_results_form() -> None:
    assert shapes.parse("served+few").served
    for wrong in ("served1000", "served+full", "served+signal"):
        with pytest.raises(ValueError, match="shape"):
            shapes.parse(wrong)


async def test_passage_shows_the_paragraphs_around_the_match() -> None:
    found = await shapes.search_text(shapes.parse("passage50"), "needle", RESULT, _read, 50)

    assert "The needle is here.\n\nTail." in found.text
    assert "filler filler" not in found.text
    assert shapes.passage("short", "short", 100) == "short"
    assert shapes.passage("x" * 400, "", 100) == "x" * 100  # one long paragraph is cut


async def test_the_signal_says_when_a_search_found_nothing_good() -> None:
    signal = shapes.parse("text+signal")

    empty = await shapes.search_text(signal, "msgpack", {**RESULT, "results": []}, _read, 0)
    weak = await shapes.search_text(signal, "needle with MessagePack", RESULT, _read, 0)
    good = await shapes.search_text(signal, "the needle section", RESULT, _read, 0)

    assert (empty.weak, weak.weak, good.weak) == (True, True, False)
    assert shapes.NOTHING in empty.text
    assert "no result contains `messagepack`" in weak.text
    assert "Weak match" not in good.text
    assert shapes.missing("How does Foo.bar work with the cache?", "foo.bar") == ["cache"]
    only_empty = shapes.parse("text+nothing")
    quiet = await shapes.search_text(only_empty, "needle with MessagePack", RESULT, _read, 0)
    said = await shapes.search_text(only_empty, "msgpack", {**RESULT, "results": []}, _read, 0)
    assert (quiet.weak, said.weak) == (False, True)  # `nothing` speaks only on an empty result


async def test_the_tool_list_can_be_shorter() -> None:
    async with Client(docs_server()) as client:
        listed = [
            ToolDefinition(
                name=t.name, description=t.description, parameters_json_schema=t.input_schema
            )
            for t in await client.list_tools()
        ]

    few = shapes.definitions(shapes.parse("few"), listed)
    brief = shapes.definitions(shapes.parse("brief+full+detail"), listed)
    search = next(t for t in brief if t.name == "search_docs")

    assert {t.name for t in few} == {"search_docs", "read_chunk"}  # the stand-in's of FEW_TOOLS
    assert search.description == shapes.BRIEF["search_docs"][0]
    assert set(search.parameters_json_schema["properties"]) == {
        "library",
        "query",
        "ref",
        "limit",
        "detail",
    }
    assert search.parameters_json_schema["required"] == ["library", "ref", "query"]
    assert shapes.list_chars(few) < shapes.list_chars(listed)
    assert shapes.budget_of(shapes.parse("full100"), "detailed") == 300


async def test_a_shaped_configuration_is_compared_with_the_first_one(tmp_path: Path) -> None:
    corpus, cases = golden()

    report = await run_bench(
        cases,
        corpus,
        {},
        agent_models=[SEARCHING],
        judge_model=OFFLINE_JUDGE,
        arms=parse_arms(["exactdocs"]),
        retrieval=[
            RetrievalConfig.parse("bm25:mode=bm25"),
            RetrievalConfig.parse("full:mode=bm25,shape=full100+detail+hints"),
        ],
        work_dir=tmp_path,
        tools=stand_in_tools,
        models=searching_models,
    )

    rows = {(r.retrieval, r.case): r for r in report.questions}
    plain = rows["bm25", "demo v1: How do I install the package?"]
    shaped = rows["full", "demo v1: How do I install the package?"]
    assert plain.answer.startswith("{")  # the server's structured content
    assert shaped.answer.startswith("1 results (mode bm25).")  # the shape's text
    assert CHUNKS[0]["content"] in shaped.answer
    assert shaped.chunks_read == ["v1-install@v1"]  # shown whole by the search: read
    assert (plain.grounded, shaped.grounded) == (False, True)
    assert shaped.tool_calls[0].result_chars == len(shaped.answer)
    assert (
        "detail" not in shaped.tool_calls[0].args
    )  # the shape's argument never reaches the server
    assert report.meta.retrieval["full"]["shape"] == "full100+detail+hints"
    cell = next(c for c in report.cells if c.retrieval == "full")
    assert cell.reference == "bm25"
    assert set(cell.reference_costs) == {
        "tool_calls",
        "tool_result_tokens",
        "input_tokens",
        "output_tokens",
    }
    assert cell.tool_result_tokens is not None
    text = report_markdown(report)
    assert "## Tool results" in text
    assert "| Tool calls | Tool-result tokens | Input tokens | Output tokens |" in text


async def test_a_recorded_report_s_answers_are_kept_and_only_the_new_configuration_is_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus, cases = golden()

    async def bench(*shaped: str, done: dict[JobKey, QuestionResult] | None = None) -> BenchReport:
        return await run_bench(
            cases,
            corpus,
            {},
            agent_models=[SEARCHING],
            judge_model=OFFLINE_JUDGE,
            arms=parse_arms(["exactdocs"]),
            retrieval=[RetrievalConfig.parse(t) for t in ("bm25:mode=bm25", *shaped)],
            work_dir=tmp_path,
            tools=stand_in_tools,
            models=searching_models,
            done=done,
        )

    first = await bench()
    done = {(q.agent_model, q.arm, q.retrieval, q.case): q for q in first.questions}

    second = await bench("text:mode=bm25,shape=text", done=done)

    assert second.meta.resumed == len(cases)
    assert [q for q in second.questions if q.retrieval == "bm25"] == first.questions
    recorded = tmp_path / "recorded.json"
    recorded.write_text(first.model_dump_json(), encoding="utf-8")
    assert BenchReport.model_validate_json(recorded.read_text(encoding="utf-8")) == first
    monkeypatch.chdir(tmp_path)
    assert (
        main(["run", "--offline", "--retrieval", "x:shape=tiny", "--resume-from", str(recorded)])
        == 2
    )


async def test_the_replay_measures_each_shape_with_no_model() -> None:
    corpus, cases = golden()
    server = docs_server()

    @server.tool(name="resolve-library-id")
    def resolve(libraryName: str, query: str) -> str:  # ruff: ignore[non-lowercase-parameter-name]
        """Find the library."""
        return f"{libraryName}: {LIBRARY} ({query})"

    async with Client(server) as client:
        report = await replay(
            bench_dataset(cases, corpus),
            Server(client),
            ["json", "full100+signal+few"],
            selection="all",
        )

    plain, full = report.cells
    assert (plain.tools, full.tools) == (4, 3)
    assert full.tool_list_tokens < plain.tool_list_tokens
    assert plain.in_search is not None
    assert full.in_search is not None
    assert (plain.in_search.mean, full.in_search.mean) == (0, 1)  # snippets never hold the answer
    assert plain.calls is not None
    assert full.calls is not None
    assert (plain.calls.mean, full.calls.mean) == (3, 2)  # no read_chunk after a whole chunk
    assert full.versus["calls"].difference == -1
    assert plain.weak_unanswerable is None  # no signal without the switch
    assert full.weak_unanswerable is not None
    assert full.weak_unanswerable.mean == 1  # "Which file holds the settings?" finds nothing
    text = markdown(report)
    assert "## Against `json`, on the same questions" in text
    assert "| `full100+signal+few` | 3 |" in text
