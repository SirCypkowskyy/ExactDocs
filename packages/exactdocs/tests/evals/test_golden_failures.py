"""The reading of the default search's failures (#732): its file, its checks, its tables."""

import pytest
from pydantic_evals import Case

from retrieval_eval.bench_pages import failures_block_of
from retrieval_eval.dataset import Answer, CaseInfo, Hit, Question
from retrieval_eval.golden import GoldenCase, load_golden
from retrieval_eval.golden_failures import (
    FailedCase,
    Failures,
    failure_problems,
    failures_block,
    has_identifier,
    load_failures,
    run_problems,
)
from retrieval_eval.retrieval_bench import Budget, ConfigResult, RetrievalBenchReport, Row


def _cases(answerable: int) -> list[GoldenCase]:
    hit = Hit(version="v1", article="a.md", heading_path=[])
    return [
        Case(
            name=f"a v1: how-to {n}",
            inputs=Question(query=f"how-to {n}", version="v1", project="a"),
            metadata=CaseInfo(kind="how-to"),
            expected_output=Answer(hits=[hit], reference="r"),
        )
        for n in range(answerable)
    ]


def _row(case: str, rank: int | None, *, answerable: bool = True) -> Row:
    return Row(
        case=case, kind="how-to", project="a", answerable=answerable, rank=rank, ndcg=0.0,
        sections=1, section_ranks=(), wrong_version=False, empty=False, search_ms=1.0, tokens=0,
        usd=0.0, context_tokens=900, tokens_to_hit=300 if rank else None,
    )  # fmt: skip


def _result(rows: list[Row]) -> ConfigResult:
    return ConfigResult(
        configuration="bm25", chunking="default", budget=Budget.NONE, mode="bm25", rerank=None,
        status="ran",
    ).with_breakdowns(rows)  # fmt: skip


def _failures(*entries: tuple[str, int | None, str]) -> Failures:
    return Failures(
        run={"configuration": "bm25", "chunking": "default", "golden": "x", "report": "r.json"},
        causes={"vocabulary": "Other words.", "other": "None of the above."},
        cases=[FailedCase(case=c, rank=r, cause=cause, note="n | n") for c, r, cause in entries],
    )


def test_the_reading_must_cover_the_run_with_causes_of_its_list() -> None:
    cases = _cases(3)
    one, two, three = (c.name or "" for c in cases[:3])
    result = _result(
        [_row(one, 1), _row(two, 3), _row(three, None), _row("u", None, answerable=False)]
    )

    good = _failures((two, 3, "vocabulary"), (three, None, "other"))
    assert failure_problems(good, cases) == []
    assert run_problems(good, result) == []
    block = failures_block(good, cases, result)
    assert "| `vocabulary` |  | 1 | 1 |" in block  # found, not first
    assert "| `other` | 1 |  | 1 |" in block  # a miss at five
    assert "n \\| n" in block

    bad = _failures(
        (one, 2, "vocabulary"), (two, 4, "made-up"), (two, 4, "other"), ("gone", 2, "other")
    )
    assert failure_problems(bad, cases) == [
        f"{two}: cause 'made-up' is not in the list",
        f"{two}: in failures.yaml twice",
        "gone: in failures.yaml, but no answerable case",
    ]
    assert run_problems(bad, result) == [
        f"{one}: in failures.yaml, but first in the run",
        f"{two}: rank 4 in failures.yaml, 3 in the run",
        f"{three}: not first in the run, but not in failures.yaml",
        "gone: in failures.yaml, but first in the run",
    ]
    with pytest.raises(ValueError, match="not in the list"):
        failures_block(bad, cases, result)


@pytest.mark.parametrize(
    ("query", "held"),
    [
        ("What is the default cacheTime of useQuery?", True),
        ("Can I still register handlers with on_startup?", True),
        ("What does require() load in a sandboxed preload script?", True),
        ("How do I pass --inspect to the main process?", True),
        ("What should I use instead of .strict()?", True),
        ("Why does my query refetch every time the window gets focus?", False),
        ("How do I turn off the sandbox for just one window?", False),
    ],
)
def test_an_identifier_is_told_by_its_spelling(query: str, *, held: bool) -> None:
    assert has_identifier(query) is held


def test_the_recorded_reading_fits_the_golden_set_and_the_recorded_run() -> None:
    failures = load_failures()

    assert failure_problems(failures, load_golden().cases) == []
    assert "| all | 23 | 55 | 78 |" in failures_block_of(_recorded())


def _recorded() -> RetrievalBenchReport:
    from retrieval_eval.bench_pages import RESULTS  # ruff: ignore[import-outside-top-level]

    return RetrievalBenchReport.model_validate_json((RESULTS / "retrieval.json").read_text("utf-8"))


def test_a_reading_of_another_golden_set_is_said_so() -> None:
    report = _recorded().model_copy(update={"golden": "sha256:other"})

    assert "Read the failures again." in failures_block_of(report)
