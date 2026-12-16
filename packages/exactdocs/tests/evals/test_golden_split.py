"""The golden set's tuning and held-out parts (#732): the draw, the recorded file, ``--part``."""

from collections import Counter
from pathlib import Path

import yaml
from pydantic_evals import Case, Dataset

from retrieval_bench_stand_ins import tiny_corpus
from retrieval_eval.dataset import Answer, CaseInfo, Hit, Question, fingerprint
from retrieval_eval.golden import GoldenCase, load_golden
from retrieval_eval.golden_cli import main as golden_main
from retrieval_eval.golden_split import (
    SPLIT_SEED,
    Split,
    draw_split,
    load_split,
    part_of,
    split_problems,
)
from retrieval_eval.grid_cli import REPORT_NAME, GridReport
from retrieval_eval.grid_cli import main as grid_main
from retrieval_eval.retrieval_bench import RetrievalBenchReport
from retrieval_eval.retrieval_bench_cli import main as bench_main

HELD = "demo v1: How do I install the demo package?"


def _case(project: str, kind: str, number: int) -> GoldenCase:
    hits = [] if kind == "unanswerable" else [Hit(version="v1", article="a.md", heading_path=[])]
    return Case(
        name=f"{project} v1: {kind} {number}",
        inputs=Question(query=f"{kind} {number}", version="v1", project=project),
        metadata=CaseInfo(kind=kind),  # ty: ignore[invalid-argument-type]
        expected_output=Answer(hits=hits, reference="r"),
    )


def _cases(sizes: dict[tuple[str, str], int]) -> list[GoldenCase]:
    return [_case(p, k, i) for (p, k), n in sizes.items() for i in range(n)]


def test_the_draw_holds_out_half_of_every_stratum_and_is_reproducible() -> None:
    sizes = {
        ("a", "how-to"): 10,
        ("a", "conceptual"): 7,
        ("b", "how-to"): 5,
        ("b", "unanswerable"): 3,
    }
    cases = _cases(sizes)

    held = draw_split(cases, seed=1)

    assert held == draw_split(list(reversed(cases)), seed=1)  # the order of the cases is no input
    assert held != draw_split(cases, seed=2)
    count = Counter(tuple(name.split(" ")[i] for i in (0, 2)) for name in held)
    # an odd stratum's odd case goes to the held-out part and the tuning part in turn
    assert count == {
        ("a", "conceptual"): 4,
        ("a", "how-to"): 5,
        ("b", "how-to"): 2,
        ("b", "unanswerable"): 2,
    }
    assert split_problems(cases, Split(seed=1, drawn_from="x", held_out=held)) == []


def test_a_split_that_names_no_case_or_is_lopsided_is_a_problem() -> None:
    cases = _cases({("a", "how-to"): 4})
    names = [c.name or "" for c in cases]

    problems = split_problems(cases, Split(seed=1, drawn_from="x", held_out=[*names[:3], "gone"]))

    assert problems == [
        "gone: held out in split.yaml, but no such case",
        "split.yaml: a how-to has 3 held-out cases of 4, not half",
    ]
    twice = Split(seed=1, drawn_from="x", held_out=[names[0], names[0], names[1]])
    assert "split.yaml lists a held-out case twice" in split_problems(cases, twice)


def test_a_part_is_the_cases_the_split_puts_in_it() -> None:
    cases = _cases({("a", "how-to"): 4})
    dataset = Dataset[Question, Answer, CaseInfo](name="golden", cases=cases)
    split = Split(seed=1, drawn_from="x", held_out=[cases[1].name or "", cases[3].name or ""])

    tuning, held = part_of(dataset, "tuning", split), part_of(dataset, "held-out", split)

    assert [c.name for c in held.cases] == [cases[1].name, cases[3].name]
    assert [c.name for c in tuning.cases] == [cases[0].name, cases[2].name]
    assert fingerprint(held) != fingerprint(tuning)


def test_cases_added_after_the_draw_are_held_out_and_left_out_of_the_balance() -> None:
    cases = _cases({("a", "how-to"): 4})
    names = [c.name or "" for c in cases]
    dataset = Dataset[Question, Answer, CaseInfo](name="golden", cases=cases)
    split = Split(seed=1, drawn_from="x", held_out=[names[0]], added=names[2:])

    assert split_problems(cases, split) == []  # 1 of the 2 drawn cases held out
    assert [c.name for c in part_of(dataset, "held-out", split).cases] == [names[0], *names[2:]]
    again = split.model_copy(update={"added": [names[0], "gone"]})
    assert split_problems(cases, again)[:1] == ["gone: held out in split.yaml, but no such case"]
    assert "split.yaml lists a held-out case twice" in split_problems(cases, again)


def test_the_recorded_split_fits_the_golden_set() -> None:
    golden = load_golden()
    split = load_split()

    assert split_problems(golden.cases, split) == []
    assert split.seed == SPLIT_SEED
    drawn = Dataset[Question, Answer, CaseInfo](
        name="golden", cases=[c for c in golden.cases if c.name not in split.added]
    )
    sizes = [len(part_of(drawn, part, split).cases) for part in ("tuning", "held-out")]
    assert abs(sizes[0] - sizes[1]) <= 1
    if split.drawn_from == fingerprint(drawn):  # until drawn cases are changed or renamed
        assert split.held_out == draw_split(drawn.cases, split.seed)
    held = part_of(golden, "held-out", split).cases
    # #746: 5 points with 10% of the cases changing is detected at 80% power from about 310
    assert sum(bool(c.expected_output and c.expected_output.hits) for c in held) >= 310


def test_the_split_command_records_the_draw_and_validate_checks_it(tmp_path: Path) -> None:
    args = tiny_corpus(tmp_path)
    files = args[:6]  # the corpus, the cases and the cache

    assert golden_main(["split", *files, "--seed", "7"]) == 0

    split = load_split(tmp_path / "split.yaml")
    assert (split.seed, split.held_out) == (7, [HELD])  # two strata of one case: one to each part
    assert split.drawn_from == fingerprint(load_golden(tmp_path / "cases"))
    assert golden_main(["validate", *files]) == 0
    recorded = split.model_copy(update={"held_out": [HELD, "demo v1: gone"]})
    (tmp_path / "split.yaml").write_text(yaml.safe_dump(recorded.model_dump()), "utf-8")
    assert golden_main(["validate", *files]) == 1


def test_the_benchmark_and_the_grid_ask_one_part(tmp_path: Path) -> None:
    args = tiny_corpus(tmp_path)
    assert golden_main(["split", *args[:6]]) == 0
    grid = tmp_path / "matrix.yaml"
    grid.write_text(
        yaml.safe_dump({"defaults": {"none": "bm25@default"}, "cells": [{"app": "bm25"}]})
    )

    out = tmp_path / "bench"
    assert bench_main([*args, "--configs", "bm25", "--chunkings", "default", "--out", str(out),
                       "--part", "held-out"]) == 0  # fmt: skip
    bench = RetrievalBenchReport.model_validate_json((out / "retrieval.json").read_text("utf-8"))
    assert (bench.part, bench.cases) == ("held-out", 1)
    assert [row.case for row in bench.results[0].rows] == [HELD]
    assert "its held-out part" in (out / "retrieval.md").read_text("utf-8")

    out = tmp_path / "grid"
    assert grid_main([*args, "--grid", str(grid), "--out", str(out), "--part", "tuning"]) == 0
    report = GridReport.model_validate_json((out / f"{REPORT_NAME}.json").read_text("utf-8"))
    assert (report.bench.part, report.bench.cases) == ("tuning", 1)
    assert [row.case for row in report.bench.results[0].rows] != [HELD]
