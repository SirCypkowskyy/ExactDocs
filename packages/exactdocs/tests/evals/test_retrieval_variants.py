"""Eval-only variants of the default search (#732): the index, each setting, the command."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError
from pydantic_evals import Case

from retrieval_bench_stand_ins import tiny_corpus
from retrieval_eval.dataset import Answer, CaseInfo, Hit, Question
from retrieval_eval.golden import GoldenCase
from retrieval_eval.golden_cli import main as golden_main
from retrieval_eval.ingestion import Chunk
from retrieval_eval.retrieval_bench import RetrievalBenchReport
from retrieval_eval.retrieval_bench_cli import main as bench_main
from retrieval_eval.variants import (
    REPORT_NAME,
    VARIANTS_FILE,
    Index,
    Scores,
    Variant,
    answer_of,
    load_variants,
    main,
    ranked,
)


def _chunk(chunk_id: str, heading: str, content: str) -> Chunk:
    return Chunk(
        heading_path=(heading,), content=content, headings=((heading,),), chunk_id=chunk_id
    )


@pytest.fixture
def index() -> Iterator[Index]:
    guide = [
        _chunk("faq", "How do I flip the switch?", "Use the lever."),
        _chunk("strict", "Objects", "Call `.strict()` to refuse unknown keys. " * 3),
        _chunk("events", "Events", "Handlers are validated before each event. Long text. " * 20),
    ]
    other = [_chunk("copy", "Objects", "Call `.strict()` to refuse unknown keys. " * 3)]
    found = Index.of(
        {
            ("demo", "v1"): {"guide.md": guide, "other.md": other},
            ("demo", "v2"): {"guide.md": guide},
        }
    )
    yield found
    found.close()


def _case(query: str, version: str = "v1") -> GoldenCase:
    return Case(
        name=f"demo {version}: {query}",
        inputs=Question(query=query, version=version, project="demo"),
        metadata=CaseInfo(kind="how-to"),
        expected_output=Answer(
            hits=[Hit(version=version, article="guide.md", heading_path=["Objects"])], reference="r"
        ),
    )


def _ids(
    index: Index, variant: Variant, case: GoldenCase, scores: dict[str, Scores] | None = None
) -> list[str]:
    return [index.chunks[at].chunk.chunk_id for at, _ in ranked(variant, case, index, scores or {})]


def test_a_file_that_is_the_same_in_two_versions_is_one_entry_and_a_version_is_a_hard_filter(
    index: Index,
) -> None:
    assert len(index.chunks) == 7
    assert len(set(index.entries)) == 4  # guide.md's three chunks once, other.md's one
    assert _ids(index, Variant(name="bm25"), _case("lever", "v2")) == ["faq"]


def test_the_question_s_filler_is_left_out_of_a_content_query(index: Index) -> None:
    case = _case("How do I refuse unknown keys?")

    assert _ids(index, Variant(name="bm25"), case)[0] == "faq"  # the heading holds `how do I`
    assert _ids(index, Variant(name="content", query="content"), case)[0] in {"strict", "copy"}


def test_clean_tokens_find_a_method_written_with_its_dot_and_stemming_an_ending(
    index: Index,
) -> None:
    def text_only(**settings: object) -> Variant:
        return Variant(name="v", weights=(20, 4, 1, 0), **settings)  # ty: ignore[invalid-argument-type]

    def scores(variant: Variant) -> set[float]:
        return {score or 0.0 for _, score in ranked(variant, _case("strict"), index, {})}

    # indexed as `.strict`: only the identifiers column, weighted 0 here, holds `strict`
    assert scores(text_only()) == {0.0}
    assert min(scores(text_only(tokens="clean"))) > 0
    assert _ids(index, text_only(), _case("validate handler")) == []
    assert _ids(index, text_only(stem=True), _case("validate handler")) == ["events"]


def test_the_recorded_variants_file_loads_with_one_name_per_variant() -> None:
    declared = load_variants(VARIANTS_FILE)

    assert declared[0].name == "bm25"
    assert len({v.name for v in declared}) == len(declared)
    assert "hybrid:bge-small-cpu" in {v.name for v in declared}  # what --against picks


def test_weights_are_one_per_column_of_the_variant_s_table() -> None:
    assert Variant(name="v", tokens="beside", weights=(0, 0, 0, 0, 20, 4, 1)).weights
    with pytest.raises(ValueError, match="one weight per column"):
        Variant(name="v", tokens="beside", weights=(20, 4, 1, 0))


def _single(*chunks: Chunk) -> Index:
    return Index.of({("demo", "v1"): {f"{c.chunk_id}.md": [c] for c in chunks}})


def test_a_proximity_boost_puts_the_words_of_the_question_found_together_first() -> None:
    apart = _chunk("apart", "Notes", "Keys are refused. Unknown fields are kept. Keys stay.")
    together = _chunk("together", "Notes", "Refuse unknown keys. Some other words here too.")
    index = _single(apart, together)
    case = _case("How do I refuse unknown keys?")
    try:
        assert _ids(index, Variant(name="bm25"), case)[0] == "apart"
        assert _ids(index, Variant(name="p", proximity=0), case)[0] == "together"
        assert _ids(index, Variant(name="n", proximity=3), case)[0] == "together"
    finally:
        index.close()


def _text_scores(index: Index, query: str, **settings: object) -> list[float]:
    variant = Variant(name="v", weights=(0, 0, 1, 0), **settings)  # ty: ignore[invalid-argument-type]
    return [score or 0.0 for _, score in ranked(variant, _case(query), index, {})]


def test_a_prefix_match_finds_an_identifier_by_the_start_of_its_name() -> None:
    index = _single(_chunk("longer", "Parsing", "Call `.safeParseAsync()` on the schema."))
    try:
        # matched by its parts in the identifiers column only, weighted 0 here
        assert _text_scores(index, "What does safeParse return?") == [0.0]
        assert _text_scores(index, "What does safeParse return?", prefix="identifiers")[0] > 0
        assert _text_scores(index, "safeparse", prefix="identifiers") == []
        assert _text_scores(index, "safeparse", prefix="all")[0] > 0
    finally:
        index.close()


def test_split_tokens_index_an_identifier_whole_and_in_parts_in_every_column() -> None:
    index = _single(_chunk("policy", "Retries", "Set `retryPolicy` on the client."))
    try:
        assert _text_scores(index, "policy") == [0.0]
        assert _text_scores(index, "policy", tokens="split")[0] > 0
        assert _text_scores(index, "retryPolicy", tokens="split")[0] > 0
    finally:
        index.close()


def test_news_pages_rank_lower_unless_the_question_asks_what_changed() -> None:
    note = _chunk("note", "Unknown keys", "Refuse unknown keys with strict objects.")
    guide = _chunk("guide", "Objects", "Unknown keys are refused by strict objects, as said.")
    index = Index.of({("demo", "v1"): {"docs/blog/release.md": [note], "docs/guide.md": [guide]}})
    lower = Variant(name="n", news_weight=0.1)
    try:
        assert _ids(index, Variant(name="bm25"), _case("refuse unknown keys"))[0] == "note"
        assert _ids(index, lower, _case("refuse unknown keys"))[0] == "guide"
        assert _ids(index, lower, _case("do objects still refuse unknown keys"))[0] == "note"
    finally:
        index.close()


def test_a_reranker_reorders_its_first_candidates_only(index: Index) -> None:
    case = _case("How do I refuse unknown keys?")
    plain = _ids(index, Variant(name="bm25"), case)
    said = Scores(
        model="m", scores={case.name or "": {plain[-1]: 9.0, plain[0]: 1.0, plain[1]: 5.0}}
    )

    reranked = _ids(index, Variant(name="r", rerank="m"), case, {"m": said})
    shallow = _ids(index, Variant(name="r", rerank="m", rerank_top_n=2), case, {"m": said})

    assert reranked == [plain[-1], plain[1], plain[0]]
    assert shallow == [plain[1], plain[0], plain[2]]


def test_a_dense_ranking_is_fused_by_rank_or_by_scaled_score(index: Index) -> None:
    case = _case("How do I refuse unknown keys?")
    dense = Scores(model="e", scores={case.name or "": {"events": 0.9, "strict": 0.8, "gone": 0.7}})

    by_rank = _ids(index, Variant(name="h", dense="e"), case, {"e": dense})
    by_score = _ids(
        index, Variant(name="h", dense="e", fusion="convex", alpha=1.0), case, {"e": dense}
    )

    assert set(by_rank) == {"faq", "strict", "copy", "events"}  # a chunk of no version is dropped
    assert by_rank[0] == "strict"  # high in both halves
    assert by_score[0] == "events"  # alpha 1: the dense half alone decides
    lexical = Variant(name="h", dense="e", fusion="convex", alpha=0.0)
    assert _ids(index, lexical, case, {"e": dense})[0] == _ids(index, Variant(name="b"), case)[0]
    shallow = _ids(index, Variant(name="h", dense="e", depth=1), case, {"e": dense})
    words = _ids(index, Variant(name="b"), case)
    assert set(shallow) == {words[0], "events"}  # each half hands over its best one only


def test_less_is_returned_by_count_by_score_and_by_budget(index: Index) -> None:
    case = _case("How do I refuse unknown keys event?")
    everything = ranked(Variant(name="bm25"), case, index, {})
    top = everything[0][1] or 0.0

    assert len(ranked(Variant(name="k", results=2), case, index, {})) == 2
    kept = ranked(Variant(name="s", min_score_ratio=0.99), case, index, {})
    assert kept[0] == everything[0]
    assert all((score or 0.0) >= 0.99 * top for _, score in kept)
    assert len(kept) < len(everything)
    assert len(ranked(Variant(name="b", token_budget=1), case, index, {})) == 1  # always one
    with pytest.raises(ValidationError, match="reads BM25's scores only"):
        Variant(name="x", min_score_ratio=0.5, rerank="m")


def test_results_are_grouped_by_article_as_the_search_groups_them(index: Index) -> None:
    case = _case("How do I refuse unknown keys?")
    variant = Variant(name="bm25")
    order = ranked(variant, case, index, {})

    grouped = answer_of(variant, case, index, order)
    apart = answer_of(Variant(name="c", group_by="chunk"), case, index, order)

    assert [h.group for h in apart.hits] == [None] * len(order)
    assert [h.group for h in grouped.hits] == sorted(h.group or 0 for h in grouped.hits)
    assert {h.chunk_id for h in grouped.hits} == {h.chunk_id for h in apart.hits}
    assert all(h.tokens for h in grouped.hits)


def test_the_command_tests_every_variant_against_the_shipped_search(tmp_path: Path) -> None:
    args = tiny_corpus(tmp_path)
    assert golden_main(["split", *args[:6]]) == 0
    variants = tmp_path / "variants.yaml"
    declared = [
        {"name": "bm25"},
        {"name": "content", "query": "content"},
        {"name": "one", "results": 1},
        {"name": "reranked", "rerank": "model"},
        {"name": "unscored", "rerank": "missing"},
        {"name": "shipped", "prefix": "all", "tokens": "beside"},
    ]
    variants.write_text(yaml.safe_dump({"variants": declared}), "utf-8")
    assert [v.name for v in load_variants(variants)][:2] == ["bm25", "content"]
    run = [*args[:6], "--variants", str(variants), "--scores", str(tmp_path / "scores")]

    out = tmp_path / "first"
    assert (
        main(
            [
                *run,
                *("--out", str(out), "--only", "one"),
                *("--candidates", str(tmp_path / "c.json"), "--chunks", str(tmp_path / "k.json")),
            ]
        )
        == 0
    )
    corpus = json.loads((tmp_path / "k.json").read_text("utf-8"))
    assert {"name", "query", "project", "version"} <= set(corpus["cases"][0])
    assert {"chunk_id", "project", "version", "text"} <= set(corpus["chunks"][0])
    listed = json.loads((tmp_path / "c.json").read_text("utf-8"))
    best = listed[0]["candidates"][0]
    assert {"chunk_id", "article", "heading_path", "text"} <= set(best)
    (tmp_path / "scores").mkdir()
    scores = Scores(
        model="m",
        scores={listed[0]["name"]: {best["chunk_id"]: 1.0}},
        latency_ms={listed[0]["name"]: 250.0},
    )
    (tmp_path / "scores" / "model.json").write_text(scores.model_dump_json(), "utf-8")

    out = tmp_path / "held"
    assert main([*run, "--out", str(out), "--part", "held-out"]) == 0

    report = RetrievalBenchReport.model_validate_json(
        (out / f"{REPORT_NAME}.json").read_text("utf-8")
    )
    by_name = {r.configuration: r for r in report.results}
    assert list(by_name) == ["bm25", "content", "one", "reranked", "unscored", "shipped"]
    assert (report.part, report.cases) == ("held-out", 1)
    assert by_name["unscored"].status == "unavailable"
    assert "variant_scores.py" in (by_name["unscored"].reason or "")
    assert by_name["content"].versus_default is not None
    assert by_name["reranked"].budget == "local"
    assert by_name["reranked"].rows[0].search_ms >= 250.0  # the reranker's recorded time counts
    assert (out / f"{REPORT_NAME}.md").read_text("utf-8").startswith("# Retrieval variants")

    out = tmp_path / "against"
    assert main([*run, "--out", str(out), "--against", "content", "--only", "bm25"]) == 0
    report = RetrievalBenchReport.model_validate_json(
        (out / f"{REPORT_NAME}.json").read_text("utf-8")
    )
    assert [r.configuration for r in report.results] == ["content", "bm25"]
    assert report.results[1].versus_default is not None
    assert report.results[1].versus_default.configuration == "content"
    assert main([*run, "--out", str(out), "--against", "nothing"]) == 2

    # the search shipped since #732 gives each case the rank the app's own search gives it
    plain = ["--configs", "bm25", "--chunkings", "default", "--part", "held-out"]
    assert bench_main([*args, *plain, "--out", str(tmp_path / "app")]) == 0
    text = (tmp_path / "app" / "retrieval.json").read_text("utf-8")
    app = RetrievalBenchReport.model_validate_json(text)
    assert [r.rank for r in by_name["shipped"].rows] == [r.rank for r in app.results[0].rows]
