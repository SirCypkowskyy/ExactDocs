"""The text a model reads of a ``search_docs`` result: whole chunks, best first (#748)."""

import json
from pathlib import Path
from typing import Any

from exactdocs.retrieval.adapters.driving.mcp import format_search
from exactdocs.retrieval.constants import NOT_SHOWN, WHOLE_FIRST_CHUNK_TOKEN_CAP
from exactdocs.retrieval.dtos import (
    RankedChunkOut,
    SearchDocsResult,
    SearchDocsTextResult,
    SearchResultOut,
)
from exactdocs.retrieval.kinds import Detail
from exactdocs.retrieval.models import FallbackReason, default_token_budget
from exactdocs.retrieval.use_cases._response_size import text_budget
from exactdocs.retrieval.use_cases._results import article_groups
from exactdocs_kernel import NOTICE

SHA = "c" * 40
LINK = f"https://example.com/blob/{SHA}"
PACKAGE = Path(__file__).resolve().parents[2]


def result(score: float, size: int, *, name: str, article: str = "docs/a.md") -> RankedChunkOut:
    return RankedChunkOut(
        result=SearchResultOut(
            chunk_id=f"id-{name}",
            article_path=article,
            heading_path=["Guide", name],
            anchor=name,
            position=0,
            total=2,
            prev_chunk_id=None,
            next_chunk_id=None,
            commit_sha=SHA,
            source_url=f"https://example.com/blob/{SHA}/{article}",
            tags=[],
            score=score,
            snippet="snip",
            highlights=[{"start": 0, "end": 4}],
        ),
        content=name[0] * size,
    )


def search(
    *ranked: RankedChunkOut,
    reranked: int = 0,
    detail: Detail = Detail.CONCISE,
    operator_budget: int | None = None,
) -> SearchDocsTextResult:
    """A search, its results in the search's rank; the structured content groups them."""
    grouped = article_groups([r.result.article_path for r in ranked])
    found: dict[str, Any] = {
        "library": "/acme/payments",
        "version": "v1.4.0",
        "commit_sha": SHA,
        "retrieval": {"mode": "bm25", "source": "default", "steps": [{"step": "full_text"}]},
        "coverage": {"candidates": len(ranked), "reranked": reranked, "complete": True},
        "results": [ranked[i].result.model_copy(update={"group": g}) for i, g in grouped],
    }
    return SearchDocsTextResult(
        found=SearchDocsResult.model_validate(found),
        ranked=list(ranked),
        token_budget=operator_budget or text_budget(detail, reranked=reranked > 0),
        whole_first=operator_budget is None,
    )


def test_the_text_holds_whole_chunks_best_first_whatever_their_article() -> None:
    # The structured content groups them by article: a's two results, then b's better one.
    found = search(
        result(3.0, 10, name="alpha"),
        result(2.0, 10, name="beta", article="docs/b.md"),
        result(1.0, 10, name="gamma"),
    )

    text = format_search(found)

    assert (
        text.index("[chunk id-alpha") < text.index("[chunk id-beta") < text.index("[chunk id-gamma")
    )
    assert (
        f"1. docs/a.md > Guide > alpha [chunk id-alpha, part 1 of 2] {LINK}/docs/a.md\naaaaaaaaaa"
        in text
    )
    assert (
        f"2. docs/b.md > Guide > beta [chunk id-beta, part 1 of 2] {LINK}/docs/b.md\nbbbbbbbbbb"
        in text
    )
    assert NOT_SHOWN not in text


def test_the_text_follows_the_search_s_rank_not_scores_of_two_scales() -> None:
    # A reranker scored only its top N; the hit after them keeps a larger BM25 score.
    found = search(
        result(0.9, 10, name="alpha"),
        result(12.0, 10, name="beta"),
        reranked=1,
    )

    text = format_search(found)

    assert text.index("[chunk id-alpha") < text.index("[chunk id-beta")


def test_the_text_links_each_source_and_leaves_out_null_fields_and_offsets() -> None:
    text = format_search(search(result(2.0, 10, name="alpha"), result(1.0, 10, name="beta")))

    assert text.startswith(
        f"2 results from /acme/payments version v1.4.0 (commit {SHA}, mode bm25 (default): "
        "full_text)."
    )
    assert text.count(f"part 1 of 2] https://example.com/blob/{SHA}/docs/a.md\n") == 2
    for noise in ("null", "None", "highlights", "snip"):
        assert noise not in text


def test_without_a_reranker_the_chunks_fill_3000_tokens_and_the_rest_are_listed() -> None:
    found = search(
        result(4.0, 5_000, name="alpha"),
        result(3.0, 5_000, name="beta"),
        result(2.0, 5_000, name="gamma"),  # 15,000 characters: past the 12,000 of the budget
        result(1.0, 900, name="delta"),  # still fits after gamma is left out
    )

    text = format_search(found)

    assert "a" * 5_000 in text
    assert "b" * 5_000 in text
    assert "g" * 5_000 not in text
    assert (
        f"3. docs/a.md > Guide > gamma [chunk id-gamma, part 1 of 2] {LINK}/docs/a.md not shown, "
        "about 1250 tokens" in text
    )
    assert "d" * 900 in text
    assert text.endswith(NOT_SHOWN)


def test_after_a_reranker_the_chunks_fill_1000_tokens_and_the_best_comes_whole() -> None:
    found = search(
        result(2.0, 5_000, name="alpha"),  # past the 4,000 characters of the budget alone
        result(1.0, 100, name="beta"),
        reranked=2,
    )

    text = format_search(found)

    assert "a" * 5_000 in text
    assert "b" * 100 not in text
    assert f"[chunk id-beta, part 1 of 2] {LINK}/docs/a.md not shown" in text


def test_a_best_chunk_over_10000_tokens_is_listed_not_shown() -> None:
    text = format_search(search(result(1.0, 40_001, name="alpha")))

    assert "a" * 100 not in text
    assert f"[chunk id-alpha, part 1 of 2] {LINK}/docs/a.md not shown, about 10001 tokens" in text


def test_the_best_chunk_is_capped_with_the_rest_of_the_text_as_query_docs_caps_it() -> None:
    # 39,990 characters fit 10,000 tokens alone, not with the head line and the chunk's own line.
    text = format_search(search(result(1.0, 39_990, name="alpha")))

    assert "a" * 100 not in text
    assert len(text) <= 40_000


def test_detailed_carries_up_to_10000_tokens() -> None:
    chunks = [result(5.0 - i, 9_000, name=name) for i, name in enumerate("abcde")]

    concise = format_search(search(*chunks))
    detailed = format_search(search(*chunks, detail=Detail.DETAILED))

    assert concise.count(" not shown, about") == 4  # 12,000 characters: one 9,000-character chunk
    assert detailed.count(" not shown, about") == 1  # 40,000 characters: four of them
    assert "d" * 9_000 in detailed


def test_an_empty_search_says_so() -> None:
    assert format_search(search()) == (
        f"0 results from /acme/payments version v1.4.0 (commit {SHA}, mode bm25 (default): "
        "full_text)."
    )


def test_the_chunk_text_is_never_serialized() -> None:
    found = search(result(1.0, 10, name="alpha")).found

    assert "content" not in found.model_dump(mode="json")["results"][0]
    assert (
        "content"
        not in SearchDocsResult.model_json_schema(mode="serialization")["$defs"]["SearchResultOut"][
            "properties"
        ]
    )


def test_an_operator_s_budget_is_a_hard_cap_on_the_best_chunk_too() -> None:
    # 2,000 characters fit the default 3,000 tokens; the operator's 500 tokens hold the text.
    text = format_search(search(result(1.0, 2_000, name="alpha"), operator_budget=500))

    assert "a" * 100 not in text
    assert f"[chunk id-alpha, part 1 of 2] {LINK}/docs/a.md not shown, about 500 tokens" in text
    assert len(text) <= 2_000


def test_source_links_that_do_not_fit_the_budget_are_left_out() -> None:
    long = "docs/" + "%E6%96%87" * 60 + ".md"
    found = search(
        *(result(9.0 - i, 2_000, name=f"r{i}", article=f"docs/{i}.md") for i in range(5)),
        operator_budget=500,
    )
    for ranked in found.ranked:
        ranked.result.__dict__["source_url"] = f"{LINK}/{long}"

    text = format_search(found)

    assert len(text) <= 2_000
    assert text.count("[chunk id-r") == 5  # every result is still listed
    assert text.count(long) == 1  # the best result's link fits


def test_the_budgets_the_tool_and_its_docs_name_are_the_ones_the_text_packs_to() -> None:
    figures = [
        f"{default_token_budget(reranked=True):,}",
        f"{default_token_budget(reranked=False):,}",
        f"{WHOLE_FIRST_CHUNK_TOKEN_CAP:,}",
    ]
    tools = json.loads((PACKAGE / "tests/bootstrap/snapshots/mcp_tools.json").read_text())
    texts = {
        "search_docs' description": tools["search_docs"]["description"],
        "SKILL.md": (PACKAGE / "src/exactdocs/bootstrap/skill/SKILL.md").read_text(),
        "docs/mcp/tools.md": (PACKAGE.parents[1] / "docs/mcp/tools.md").read_text(),
    }

    for name, text in texts.items():
        assert all(figure in text for figure in figures), name


def test_the_text_says_what_a_doubtful_search_lacks_and_where_else_to_look() -> None:
    plain = search(result(1.0, 10, name="alpha"))
    found = plain.found.model_copy(
        update={
            "retrieval": plain.found.retrieval.model_copy(
                update={"fallback_reason": FallbackReason.EMBEDDING_IN_PROGRESS}
            ),
            "missing_words": ["tiering"],
            "related_libraries": ["/acme/storage"],
        }
    )

    head = format_search(plain.model_copy(update={"found": found})).split("\n\n")[0]

    assert "not embedded yet: full-text search answered alone" in head
    assert "None of these results holds: tiering." in head
    assert "Other libraries from the same repository: /acme/storage." in head


def test_what_a_doubtful_search_lacks_stays_within_an_operator_s_budget() -> None:
    plain = search(result(1.0, 10, name="alpha"), operator_budget=500)
    found = plain.found.model_copy(
        update={
            "missing_words": ["z" * 994],
            "related_libraries": [f"/acme/{str(i) * 194}" for i in range(5)],
        }
    )

    text = format_search(plain.model_copy(update={"found": found}))

    assert len(NOTICE) + 2 + len(text) <= 2_000
    assert "z" * 994 in text  # it fits; the libraries after it do not
    assert "Other libraries" not in text
