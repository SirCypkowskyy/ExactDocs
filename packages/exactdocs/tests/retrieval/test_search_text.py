"""The text a model reads of a ``search_docs`` result: whole chunks, best first (#748)."""

from typing import Any

from exactdocs.retrieval.adapters.driving.mcp import format_search
from exactdocs.retrieval.constants import NOT_SHOWN
from exactdocs.retrieval.dtos import SearchDocsResult

SHA = "c" * 40


def result(
    score: float, size: int, *, name: str, article: str = "docs/a.md", rank: int | None = None
) -> dict[str, Any]:
    return {
        "rank": round(-score * 1000) if rank is None else rank,  # best first, as the search ranked
        "chunk_id": f"id-{name}",
        "article_path": article,
        "heading_path": ["Guide", name],
        "anchor": name,
        "position": 0,
        "total": 2,
        "prev_chunk_id": None,
        "next_chunk_id": None,
        "commit_sha": SHA,
        "source_url": f"https://example.com/blob/{SHA}/{article}",
        "tags": [],
        "score": score,
        "snippet": "snip",
        "highlights": [{"start": 0, "end": 4}],
        "content": name[0] * size,
    }


def search(*results: dict[str, Any], reranked: int = 0) -> SearchDocsResult:
    return SearchDocsResult.model_validate(
        {
            "library": "/acme/payments",
            "version": "v1.4.0",
            "commit_sha": SHA,
            "retrieval": {"mode": "bm25", "source": "default", "steps": [{"step": "full_text"}]},
            "coverage": {"candidates": len(results), "reranked": reranked, "complete": True},
            "results": list(results),
        }
    )


def test_the_text_holds_whole_chunks_best_first_whatever_their_article() -> None:
    # Grouped by article as the structured content is: a's two results, then b's better one.
    found = search(
        result(3.0, 10, name="alpha"),
        result(1.0, 10, name="gamma"),
        result(2.0, 10, name="beta", article="docs/b.md"),
    )

    text = format_search(found)

    assert (
        text.index("[chunk id-alpha") < text.index("[chunk id-beta") < text.index("[chunk id-gamma")
    )
    assert "1. docs/a.md > Guide > alpha [chunk id-alpha, part 1 of 2]\naaaaaaaaaa" in text
    assert "2. docs/b.md > Guide > beta [chunk id-beta, part 1 of 2]\nbbbbbbbbbb" in text
    assert NOT_SHOWN not in text


def test_the_text_follows_the_search_s_rank_not_scores_of_two_scales() -> None:
    # A reranker scored only its top N; the hit after them keeps a larger BM25 score.
    found = search(
        result(0.9, 10, name="alpha", rank=0),
        result(12.0, 10, name="beta", rank=1),
        reranked=1,
    )

    text = format_search(found)

    assert text.index("[chunk id-alpha") < text.index("[chunk id-beta")


def test_the_text_leaves_out_null_fields_offsets_and_repeated_shas_and_links() -> None:
    text = format_search(search(result(2.0, 10, name="alpha"), result(1.0, 10, name="beta")))

    assert text.startswith(
        f"2 results from /acme/payments version v1.4.0 (commit {SHA}, mode bm25 (default): "
        "full_text)."
    )
    assert text.count(SHA) == 1
    for noise in ("null", "None", "highlights", "snip", "https://"):
        assert noise not in text


def test_without_a_reranker_the_chunks_fill_3000_tokens_and_the_rest_are_listed() -> None:
    found = search(
        result(4.0, 5_000, name="alpha"),
        result(3.0, 5_000, name="beta"),
        result(2.0, 5_000, name="gamma"),  # 15,000 characters: past the 12,000 of the budget
        result(1.0, 1_000, name="delta"),  # still fits after gamma is left out
    )

    text = format_search(found)

    assert "a" * 5_000 in text
    assert "b" * 5_000 in text
    assert "g" * 5_000 not in text
    assert (
        "3. docs/a.md > Guide > gamma [chunk id-gamma, part 1 of 2] not shown, about 1250 tokens"
        in text
    )
    assert "d" * 1_000 in text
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
    assert "[chunk id-beta, part 1 of 2] not shown" in text


def test_a_best_chunk_over_10000_tokens_is_listed_not_shown() -> None:
    text = format_search(search(result(1.0, 40_001, name="alpha")))

    assert "a" * 100 not in text
    assert "[chunk id-alpha, part 1 of 2] not shown, about 10001 tokens" in text


def test_detailed_carries_up_to_10000_tokens() -> None:
    found = search(*(result(5.0 - i, 9_000, name=name) for i, name in enumerate("abcde")))

    concise, detailed = format_search(found), format_search(found, detail="detailed")

    assert concise.count(" not shown, about") == 4  # 12,000 characters: one 9,000-character chunk
    assert detailed.count(" not shown, about") == 1  # 40,000 characters: four of them
    assert "d" * 9_000 in detailed


def test_an_empty_search_says_so() -> None:
    assert format_search(search()) == (
        f"0 results from /acme/payments version v1.4.0 (commit {SHA}, mode bm25 (default): "
        "full_text)."
    )


def test_the_chunk_text_is_never_serialized() -> None:
    found = search(result(1.0, 10, name="alpha"))

    assert "content" not in found.model_dump(mode="json")["results"][0]
    assert (
        "content"
        not in SearchDocsResult.model_json_schema(mode="serialization")["$defs"]["SearchResultOut"][
            "properties"
        ]
    )
