"""The benchmark pages (#349): their generated tables match the recorded runs."""

import pytest
from pydantic import BaseModel

from agent_bench.report import BenchReport
from coding_tasks.report import CodingReport
from harness_bench.report import HarnessReport
from retrieval_eval.bench_pages import (
    PAGES,
    RESULTS,
    agent_blocks,
    blocks,
    comparison_blocks,
    main,
    render,
)
from retrieval_eval.grounded_docs import GroundedDocsReport


def test_the_committed_pages_match_the_recorded_runs() -> None:
    assert main(["--check"]) == 0, "run `just bench-pages` and commit docs/benchmark/"


def test_every_generated_block_is_on_a_page() -> None:
    pages = "".join(p.read_text("utf-8") for p in PAGES.rglob("*.md"))
    for name in blocks():
        assert f"<!-- bench:{name} -->" in pages


def test_a_block_is_refilled_and_the_text_around_it_kept() -> None:
    a, b, end = "<!-- bench:a -->\n", "<!-- bench:b -->\n", "<!-- /bench -->\n"
    page = f"intro\n{a}old\n{end}middle\n{b}{end}"
    assert render(page, {"a": "A", "b": "B"}) == f"intro\n{a}A\n{end}middle\n{b}B\n{end}"


def test_a_recorded_agent_run_with_the_context7_arm_is_not_published() -> None:
    report = BenchReport.model_validate_json((RESULTS / "agent.json").read_text("utf-8"))
    arms = [*report.meta.arms, "context7"]
    with_context7 = report.model_copy(
        update={"meta": report.meta.model_copy(update={"arms": arms})}
    )

    with pytest.raises(ValueError, match="Context7's terms forbid publishing it"):
        agent_blocks(with_context7)


def test_the_run_block_says_when_the_answers_were_judged_again() -> None:
    report = BenchReport.model_validate_json((RESULTS / "agent.json").read_text("utf-8"))
    meta = report.meta.model_copy(
        update={
            "judge_model": "openrouter:z-ai/glm-5.3",
            "rejudged_at": "2026-12-11T10:00:00+00:00",
            "first_judge_model": "ollama:glm-5.3",
        }
    )

    run = agent_blocks(report.model_copy(update={"meta": meta}))["agent-run"]

    assert (
        "judge `openrouter:z-ai/glm-5.3`, which judged the answers to the answerable questions "
        "again on 2026-12-11" in run
    )
    assert "the unanswerable ones keep `ollama:glm-5.3`'s grades" in run


def test_a_recorded_coding_run_with_the_context7_arm_is_not_published() -> None:
    def load[T: BaseModel](model: type[T], name: str) -> T:
        return model.model_validate_json((RESULTS / name).read_text("utf-8"))

    harness = load(HarnessReport, "harness-bench.json")
    with_context7 = harness.model_copy(
        update={"meta": harness.meta.model_copy(update={"arms": [*harness.meta.arms, "context7"]})}
    )

    with pytest.raises(ValueError, match="Context7's terms forbid publishing it"):
        comparison_blocks(
            load(BenchReport, "agent.json"),
            load(GroundedDocsReport, "grounded-docs.json"),
            with_context7,
            load(CodingReport, "coding-tasks.json"),
        )
