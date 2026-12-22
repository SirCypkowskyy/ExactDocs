"""Steps for the failure reading and the golden set's two parts (#732).

The reading is the recorded one, checked against the run it read and the real case files; the
split runs on the retrieval benchmark's tiny corpus (``retrieval_bench_steps``), through the
commands.
"""

from behave import given, then, when
from behave.runner import Context

from retrieval_bench_stand_ins import tiny_corpus
from retrieval_eval.bench_pages import FAILURES_RUN, RESULTS, failures_block_of
from retrieval_eval.golden import load_golden
from retrieval_eval.golden_cli import main as golden_main
from retrieval_eval.golden_failures import failure_problems, load_failures, run_problems
from retrieval_eval.golden_split import SPLIT_SEED, load_split
from retrieval_eval.retrieval_bench import RetrievalBenchReport
from retrieval_eval.retrieval_bench_cli import main as bench_main


@given("the retrieval run of BM25 at default whose failures were read")
def step_recorded(context: Context) -> None:
    text = (RESULTS / FAILURES_RUN).read_text("utf-8")
    context.recorded = RetrievalBenchReport.model_validate_json(text)


@when("the questions it did not answer first are read")
def step_read(context: Context) -> None:
    context.failures = load_failures()


@then("each one is assigned one cause from a fixed list")
def step_causes(context: Context) -> None:
    failures = context.failures
    result = next(
        r for r in context.recorded.results if (r.configuration, r.chunking) == ("bm25", "default")
    )
    assert failure_problems(failures, load_golden().cases) == []
    assert run_problems(failures, result) == []
    assert {entry.cause for entry in failures.cases} <= set(failures.causes)


@then("the report counts the causes per question kind and project")
def step_counts(context: Context) -> None:
    block = failures_block_of(context.recorded)
    assert "| Cause | conceptual | cross-page | how-to | identifier-lookup |" in block, block
    assert "| Cause | electron | pydantic | starlette | tanstack-query | zod | all |" in block


@given("the golden set split once into a tuning part and a held-out part, by a recorded seed")
def step_split(context: Context) -> None:
    context.bench_args = tiny_corpus(context.bench_dir / "split")
    assert golden_main(["split", *context.bench_args[:6]]) == 0
    context.split = load_split(context.bench_dir / "split" / "split.yaml")
    assert context.split.seed == SPLIT_SEED


@when("the retrieval benchmark runs on the held-out part")
def step_run_part(context: Context) -> None:
    out = context.bench_dir / "split" / "out"
    run = ["--configs", "bm25", "--chunkings", "default", "--out", str(out), "--part", "held-out"]
    assert bench_main([*context.bench_args, *run]) == 0
    text = (out / "retrieval.json").read_text("utf-8")
    context.part_report = RetrievalBenchReport.model_validate_json(text)


@then("only the held-out questions are asked")
def step_only_held_out(context: Context) -> None:
    (result,) = context.part_report.results
    assert [row.case for row in result.rows] == context.split.held_out


@then("the report names the part and the cases it asked")
def step_names_part(context: Context) -> None:
    report = context.part_report
    assert (report.part, report.cases) == ("held-out", len(context.split.held_out))
