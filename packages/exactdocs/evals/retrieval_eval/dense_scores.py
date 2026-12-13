r"""Write a dense ranking for ``just retrieval-variants`` with ExactDocs' own local embedder (#732).

A variant with ``dense`` reads each case's dense scores from a file, so it can fuse them with BM25
without a model. This writes that file: it binds a model pulled with ``exactdocs models pull``
through ``LocalEmbeddingModels``, as the app does (``grid_cli.local_embeddings``), so a query
gets the instruction ExactDocs puts in front of it for that model
(``LOCAL_QUERY_INSTRUCTIONS``). It embeds every chunk ``--chunks`` wrote, ranks each case's
version by cosine to its question, and keeps the best ``--depth``. Only what the app cannot
express is set here: a query prefix for a model the app gives none (nomic-embed's
``search_query: ``), a passage prefix, and the token window::

    just retrieval-variants --offline --only none --chunks chunks.json
    uv run python packages/exactdocs/evals/run_dense_scores.py BAAI/bge-small-en-v1.5 \
        chunks.json scores/dense-bge-small-cpu.json --depth 200 --window 512

See docs/evals/retrieval-variants.md.
"""

import argparse
import asyncio
import json
import time
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from exactdocs.bootstrap.local_models import LocalModels
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.adapters.driven.local_models import LocalEmbeddings
from retrieval_eval.grid_cli import local_embeddings
from variant_scores import write_scores

type Ranked = tuple[dict[str, dict[str, float]], dict[str, float], dict[str, object]]
"""The scores by case and chunk ID, the time each question took to embed, and how it ran."""


def _window(embeddings: LocalEmbeddings, window: int) -> None:
    """Read at most ``window`` tokens of a passage.

    Args:
        embeddings: The bound model.
        window: The tokens.

    Raises:
        TypeError: The model's tokenizer cannot be reached (fastembed changed).
    """
    tokenizer = getattr(getattr(embeddings.embedder.model, "model", None), "tokenizer", None)
    if tokenizer is None:
        message = f"cannot cap {embeddings.name} at {window} tokens: no tokenizer reached"
        raise TypeError(message)
    tokenizer.enable_truncation(max_length=window)


async def ranked(
    embeddings: LocalEmbeddings,
    corpus: dict[str, Any],
    *,
    depth: int,
    query_prefix: str = "",
    passage_prefix: str = "",
    window: int | None = None,
) -> Ranked:
    """Rank every case's version by cosine to its question.

    Args:
        embeddings: The model, bound as the app binds it.
        corpus: What ``just retrieval-variants --chunks`` wrote.
        depth: The chunks kept per case, best first.
        query_prefix: Put in front of a question, for a model the app gives no instruction.
        passage_prefix: Put in front of each chunk.
        window: The most tokens of a chunk read; None: the model's own.

    Returns:
        The scores, the time each question took and how it ran.

    Raises:
        ValueError: A query prefix for a model the app already gives an instruction.
    """
    if query_prefix and embeddings.query_instruction:
        message = f"ExactDocs puts {embeddings.query_instruction!r} in front of a query already"
        raise ValueError(message)
    if window is not None:
        _window(embeddings, window)
    texts = sorted({c["text"] for c in corpus["chunks"]}, key=len)  # less padding per batch
    started = time.perf_counter()
    embedded = await embeddings.embed_documents([passage_prefix + t for t in texts])
    indexed = time.perf_counter() - started
    vectors = np.array(embedded.vectors)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    at = {t: i for i, t in enumerate(texts)}
    by_version: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for chunk in corpus["chunks"]:
        by_version[chunk["project"], chunk["version"]].append(chunk)
    scores: dict[str, dict[str, float]] = {}
    latency: dict[str, float] = {}
    for case in corpus["cases"]:
        found = by_version[case["project"], case["version"]]
        started = time.perf_counter()
        query = np.array((await embeddings.embed_query(query_prefix + case["query"])).vectors[0])
        latency[case["name"]] = round((time.perf_counter() - started) * 1000, 1)
        near = vectors[[at[c["text"]] for c in found]] @ (query / np.linalg.norm(query))
        scores[case["name"]] = {
            found[i]["chunk_id"]: float(near[i])
            for i in sorted(range(len(found)), key=lambda i: -near[i])[:depth]
        }
    about: dict[str, object] = {
        "kind": "dense",
        "depth": depth,
        "query_prefix": embeddings.query_instruction or query_prefix,
        "passage_prefix": passage_prefix,
        "device": "cpu",
        "texts": len(texts),
        "index_seconds": round(indexed, 1),
    }
    return scores, latency, about | ({} if window is None else {"window": window})


async def _bound(local: LocalModels, model: str) -> LocalEmbeddings:
    """Bind a pulled model as the app binds it.

    Args:
        local: The local models (closed by the caller).
        model: Its name.

    Returns:
        The model.

    Raises:
        SystemExit: It was not pulled.
    """
    bound = await local_embeddings(local)(model)
    if not isinstance(bound, LocalEmbeddings):
        raise SystemExit(str(bound))
    return bound


def main(argv: Sequence[str] | None = None) -> int:
    """Write one model's dense scores file.

    Args:
        argv: The arguments; ``sys.argv`` by default.

    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(prog="dense-scores", description=__doc__)
    parser.add_argument("model", help="a local embedding model, pulled with exactdocs models pull")
    parser.add_argument("chunks", type=Path, help="what just retrieval-variants --chunks wrote")
    parser.add_argument("out", type=Path, help="the scores file, <scores folder>/<name>.json")
    parser.add_argument("--depth", type=int, default=50, help="chunks kept per case")
    parser.add_argument("--window", type=int, help="the most tokens of a chunk read")
    parser.add_argument("--query-prefix", default="", help="for a model the app gives none")
    parser.add_argument("--passage-prefix", default="", help="put in front of each chunk")
    parser.add_argument("--models-dir", type=Path, help="default: EXACTDOCS_MODELS_DIR")
    args = parser.parse_args(argv)
    local = LocalModels(models_dir=args.models_dir or Settings().effective_models_dir)

    async def run() -> Ranked:
        """Bind the model and rank.

        Returns:
            What ``ranked`` returns.
        """
        return await ranked(
            await _bound(local, args.model),
            json.loads(args.chunks.read_text("utf-8")),
            depth=args.depth,
            query_prefix=args.query_prefix,
            passage_prefix=args.passage_prefix,
            window=args.window,
        )

    try:
        scores, latency, about = asyncio.run(run())
    finally:
        local.close()
    write_scores(args.out, args.model, about, scores, latency)
    return 0
