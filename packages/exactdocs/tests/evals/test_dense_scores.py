"""Dense scores for the variants tool (#732), written through ExactDocs' own local embedder."""

from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest

from exactdocs.retrieval.adapters.driven.local_models import (
    LocalEmbedder,
    LocalEmbeddingModels,
    LocalEmbeddings,
)
from exactdocs.retrieval.constants import LOCAL_QUERY_INSTRUCTIONS
from retrieval_eval.dense_scores import ranked


class WordEmbedding:
    """Puts a text that says `strict` on one axis and any other on the other."""

    def __init__(self) -> None:
        self.passages: list[str] = []
        self.queries: list[str] = []

    @staticmethod
    def _vector(text: str) -> list[float]:
        return [1.0, 0.1] if "strict" in text else [0.1, 1.0]

    def passage_embed(self, texts: Iterable[str], **kwargs: object) -> Iterator[list[float]]:
        del kwargs
        texts = list(texts)
        self.passages.extend(texts)
        return iter([self._vector(t) for t in texts])

    def query_embed(self, query: str | Iterable[str], **kwargs: object) -> Iterator[list[float]]:
        del kwargs
        assert isinstance(query, str)
        self.queries.append(query)
        return iter([self._vector(query)])

    def token_count(self, texts: str | Iterable[str], **kwargs: object) -> int:
        del kwargs
        return len([texts] if isinstance(texts, str) else list(texts))


@pytest.fixture
def executor() -> Iterator[ThreadPoolExecutor]:
    with ThreadPoolExecutor(max_workers=1) as pool:
        yield pool


def _bound(model: WordEmbedding, executor: ThreadPoolExecutor, name: str) -> LocalEmbeddings:
    handle = LocalEmbedder(model=model, dimensions=2, executor=executor, query_executor=executor)
    bound = LocalEmbeddingModels().bind(handle, name=f"local:{name}", dimensions=None, batch_size=2)
    assert isinstance(bound, LocalEmbeddings)
    return bound


CORPUS = {
    "cases": [{"name": "c", "query": "refuse with strict", "project": "p", "version": "v1"}],
    "chunks": [
        {"chunk_id": "strict", "project": "p", "version": "v1", "text": "call strict"},
        {"chunk_id": "other", "project": "p", "version": "v1", "text": "events"},
        {"chunk_id": "elsewhere", "project": "p", "version": "v2", "text": "strict too"},
    ],
}


async def test_a_question_is_ranked_against_its_version_with_the_app_s_instruction(
    executor: ThreadPoolExecutor,
) -> None:
    model = WordEmbedding()
    embeddings = _bound(model, executor, "BAAI/bge-small-en-v1.5")

    scores, latency, about = await ranked(embeddings, CORPUS, depth=1, passage_prefix="doc: ")

    assert list(scores["c"]) == ["strict"]  # best first, cut at the depth, v2 never ranked
    assert "c" in latency
    instruction = LOCAL_QUERY_INSTRUCTIONS["bge-small-en-v1-5"]
    assert model.queries == [instruction + "refuse with strict"]
    assert all(p.startswith("doc: ") for p in model.passages)
    assert about["query_prefix"] == instruction
    assert "window" not in about


async def test_a_query_prefix_is_only_for_a_model_the_app_gives_none(
    executor: ThreadPoolExecutor,
) -> None:
    model = WordEmbedding()
    nomic = _bound(model, executor, "nomic-ai/nomic-embed-text-v1.5")

    await ranked(nomic, CORPUS, depth=2, query_prefix="search_query: ")

    assert model.queries == ["search_query: refuse with strict"]
    bge = _bound(model, executor, "BAAI/bge-small-en-v1.5")
    with pytest.raises(ValueError, match="in front of a query already"):
        await ranked(bge, CORPUS, depth=2, query_prefix="search_query: ")


async def test_a_window_that_cannot_be_applied_fails_instead_of_being_skipped(
    executor: ThreadPoolExecutor,
) -> None:
    embeddings = _bound(WordEmbedding(), executor, "BAAI/bge-small-en-v1.5")

    with pytest.raises(TypeError, match="cannot cap"):
        await ranked(embeddings, CORPUS, depth=2, window=512)
