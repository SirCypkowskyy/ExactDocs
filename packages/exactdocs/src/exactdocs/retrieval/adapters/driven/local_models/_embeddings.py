"""Embeddings with a model in this process."""

from collections.abc import Callable, Sequence
from concurrent.futures import Executor
from dataclasses import dataclass
from functools import partial
from itertools import batched

from exactdocs.retrieval.adapters.driven.local_models._executor import run
from exactdocs.retrieval.adapters.driven.local_models._loaded import LocalEmbedder
from exactdocs.retrieval.constants._ai import (
    LOCAL_EMBEDDING_BATCH,
    LOCAL_QUERY_INSTRUCTIONS,
)
from exactdocs.retrieval.constants._spending import MAX_EMBEDDING_ERROR
from exactdocs.retrieval.errors import (
    EmbeddingFailedError,
    ProviderUnsupportedError,
)
from exactdocs.retrieval.models import EmbeddedTexts, model_key
from exactdocs.retrieval.ports.driven import Embeddings


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalEmbeddingModels:
    """Implements ``ports.driven.EmbeddingModels`` over a ``LocalEmbedder``."""

    def bind(
        self, handle: object, *, name: str, dimensions: int | None, batch_size: int
    ) -> Embeddings:
        """Wrap a loaded local model.

        Args:
            handle: What ``ModelFactory.embedder`` returned.
            name: ``<profile>:<model>``.
            dimensions: The configured dimensions, if any: a local model cannot shorten its
                vectors, so they must be the model's.
            batch_size: The most texts per call (at most ``LOCAL_EMBEDDING_BATCH``).

        Returns:
            The model.

        Raises:
            ProviderUnsupportedError: The handle is no local model, or other dimensions were
                configured than the model makes.
        """
        profile = name.partition(":")[0]
        if not isinstance(handle, LocalEmbedder):
            raise ProviderUnsupportedError(profile, "it built no local embedding model")
        if dimensions is not None and dimensions != handle.dimensions:
            reason = (
                f"the model makes vectors of {handle.dimensions} dimensions, not {dimensions}: "
                "unset EXACTDOCS_AI__EMBEDDING__DIMENSIONS"
            )
            raise ProviderUnsupportedError(profile, reason)
        return LocalEmbeddings(
            embedder=handle,
            name=name,
            batch_size=min(batch_size, LOCAL_EMBEDDING_BATCH),
            query_instruction=LOCAL_QUERY_INSTRUCTIONS.get(model_key(name.partition(":")[2]), ""),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalEmbeddings:
    """Implements ``ports.driven.Embeddings`` with a model in this process."""

    embedder: LocalEmbedder
    """The loaded model and its thread pool."""
    name: str
    """``<profile>:<model>``."""
    batch_size: int
    """The most texts per call."""
    query_instruction: str = ""
    """What the model's card puts in front of a query (``LOCAL_QUERY_INSTRUCTIONS``)."""

    async def dimensions(self) -> int:
        """Return the model's vector size (no call: the model fixes it).

        Returns:
            The size.
        """
        return self.embedder.dimensions

    async def embed_documents(self, texts: Sequence[str]) -> EmbeddedTexts:
        """Embed texts as documents, ``batch_size`` per call.

        Args:
            texts: The texts.

        Returns:
            One vector per text, and their tokens as the model's tokenizer counts them.

        Raises:
            EmbeddingFailedError: The model gave another number of vectors than texts.
        """
        vectors: list[tuple[float, ...]] = []
        tokens = calls = 0
        for batch in batched(texts, self.batch_size, strict=False):
            embedded, counted = await self._call(
                partial(self._documents, list(batch)), self.embedder.executor
            )
            if len(embedded) != len(batch):
                reason = f"{len(embedded)} vectors for {len(batch)} texts"
                raise EmbeddingFailedError(self.name, reason)
            vectors.extend(embedded)
            tokens += counted
            calls += 1
        return EmbeddedTexts(vectors=tuple(vectors), input_tokens=tokens, requests=calls)

    async def embed_query(self, text: str) -> EmbeddedTexts:
        """Embed a query as a query, behind the model card's query instruction, if it has one.

        Args:
            text: The query.

        Returns:
            Its vector and its tokens.
        """
        embedded, tokens = await self._call(
            partial(self._query, text), self.embedder.query_executor
        )
        return EmbeddedTexts(vectors=embedded, input_tokens=tokens, requests=1)

    def _documents(self, texts: list[str]) -> tuple[tuple[tuple[float, ...], ...], int]:
        """Embed documents (in the executor).

        Args:
            texts: One batch.

        Returns:
            The vectors and the tokens.
        """
        model = self.embedder.model
        vectors = tuple(
            tuple(float(x) for x in v) for v in model.passage_embed(texts, batch_size=len(texts))
        )
        return vectors, model.token_count(texts)

    def _query(self, text: str) -> tuple[tuple[tuple[float, ...], ...], int]:
        """Embed a query behind its instruction (in the executor).

        Args:
            text: The query.

        Returns:
            Its one vector and its tokens, the instruction's included.
        """
        model = self.embedder.model
        text = self.query_instruction + text
        vectors = tuple(tuple(float(x) for x in v) for v in model.query_embed(text))
        return vectors[:1], model.token_count(text)

    async def _call[T](self, call: Callable[[], T], executor: Executor) -> T:
        """Run a call on an executor, turning a failure into ``EmbeddingFailedError``.

        Args:
            call: The call.
            executor: The documents' pool or the queries'.

        Returns:
            Its result.

        Raises:
            EmbeddingFailedError: The model failed; not transient (it would fail again).
        """
        try:
            return await run(executor, call)
        except self.embedder.errors as error:
            raise EmbeddingFailedError(
                self.name, type(error).__name__[:MAX_EMBEDDING_ERROR]
            ) from None
