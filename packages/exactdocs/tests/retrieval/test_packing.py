"""How whole chunks are packed into a budget: one rule for query-docs and search_docs (#748)."""

from exactdocs.retrieval.models import Packed, default_token_budget, pack

W, P, L = Packed.WHOLE, Packed.POINTER, Packed.LEFT_OUT


def test_the_default_budget_is_1000_tokens_after_a_reranker_and_3000_without() -> None:
    assert default_token_budget(reranked=True) == 1_000
    assert default_token_budget(reranked=False) == 3_000


def test_chunks_come_whole_while_they_fit_and_a_smaller_one_may_follow_a_skipped_one() -> None:
    packed = pack([(40, 5), (40, 5), (40, 5), (10, 5)], 100, whole_first=False)

    assert packed == [W, W, L, W]


def test_a_chunk_that_could_never_fit_becomes_a_pointer_while_one_fits() -> None:
    assert pack([(90, 5), (200, 5), (200, 8)], 100, whole_first=False) == [W, P, L]


def test_the_best_chunk_comes_whole_past_the_budget_up_to_a_10000_token_answer() -> None:
    # 40,000 characters are 10,000 tokens: the overhead counts against them too.
    assert pack([(39_900, 5), (10, 5)], 4_000, overhead=100, whole_first=True) == [W, L]
    assert pack([(39_901, 5)], 4_000, overhead=100, whole_first=True) == [P]


def test_without_whole_first_the_budget_is_a_hard_cap_on_the_best_chunk_too() -> None:
    assert pack([(4_000, 5)], 4_000, overhead=100, whole_first=False) == [P]
    assert pack([(3_900, 5)], 4_000, overhead=100, whole_first=False) == [W]
