"""Eval-only variants of the default search (#732, #734, #735), each tested against it.

The retrieval benchmark measures what ExactDocs ships; the grid cuts and embeds the corpus other
ways. This tool keeps the corpus as the importer stored it and changes the **search**: which words
of the question are matched, how the index cuts and stems tokens, the column weights, a reranker or
dense scores read from a file, how the halves are fused, and how much is returned. It builds the
index in process, as ExactDocs' SQLite index is built (columns, tokenizer, weights, one entry per
stored chunk, the same order of ties), so the plain variant gives every case the rank the app
gives it, and every other variant differs from it by its settings alone. Each variant is scored by
chunk ID with the benchmark's own rows, intervals and paired tests, on one part of the golden set
(``--part``). Nothing here changes what ExactDocs ships. See docs/evals/retrieval-variants.md.
"""

import argparse
import asyncio
import fnmatch
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
import time
from collections.abc import Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Final, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from exactdocs.retrieval.adapters.driven.sqlite_fts import fts_row
from exactdocs.retrieval.constants import (
    FTS_COLUMNS,
    HEADING_WEIGHT,
    IDENTIFIERS_WEIGHT,
    PATH_WEIGHT,
    PREFIX_MIN,
    RRF_DEPTH,
    RRF_K,
    TERM_HASH_STOP_WORDS,
    TEXT_WEIGHT,
)
from exactdocs.retrieval.models import (
    ChunkId,
    EmbeddingSource,
    identifier_tokens,
    phrase_runs,
    phrase_words,
    reciprocal_rank_fusion,
    search_terms,
)
from exactdocs.retrieval.use_cases import article_groups, embedding_text
from retrieval_eval.dataset import Answer, Hit, RetrievalDataset, fingerprint
from retrieval_eval.fixture import model_free_container
from retrieval_eval.golden import (
    CASES_DIR,
    CORPUS_FILE,
    GOLDEN_DIR,
    GoldenCase,
    Project,
    default_cache_dir,
    fetch,
    load_corpus,
    load_golden,
)
from retrieval_eval.golden_cli import import_corpus, selected
from retrieval_eval.golden_run import held_match
from retrieval_eval.golden_split import PARTS, SPLIT_FILE, load_split, part_of
from retrieval_eval.ingestion import Chunk
from retrieval_eval.ingestion import tokens as estimated_tokens
from retrieval_eval.ingestion_cli import stored_chunks
from retrieval_eval.retrieval_bench import (
    Budget,
    ConfigResult,
    Recommendation,
    RetrievalBenchReport,
    against_defaults,
    markdown,
    row_of,
)
from retrieval_eval.retrieval_bench_cli import environment
from retrieval_eval.stats import DEFAULT as DEFAULT_STATS

VARIANTS_FILE: Final[Path] = GOLDEN_DIR / "variants.yaml"
"""The variants the recorded run measured."""
REPORT_DIR: Final[Path] = Path("reports/evals/variants")
"""Where a run writes its report by default."""
REPORT_NAME: Final[str] = "retrieval-variants"
"""The report's file name, without its extension."""
CHUNKING: Final[str] = "default"
"""The chunking every variant runs at: what a new library gets."""
TOKENIZER: Final[str] = "unicode61 tokenchars '-_.'"
"""The tokenizer of ExactDocs' SQLite index (``_CREATE_NEXT``)."""
NEWS_PATH: Final[re.Pattern[str]] = re.compile(
    r"(^|/)(blog|news|changelog|changes|release[-_]?notes|releases|history)(/|\.|$)", re.IGNORECASE
)
"""An article path that looks like a blog post, a changelog or release notes."""
CHANGE_WORDS: Final[re.Pattern[str]] = re.compile(
    r"\b(chang\w*|new|upgrad\w*|migrat\w*|deprecat\w*|remov\w*|renam\w*|still|anymore|"
    r"no longer|since|added|releas\w*|versions?|v\d[\w.]*|now|again|replac\w*)\b",
    re.IGNORECASE,
)
"""Words of a question that asks what changed: such a question keeps news pages at full score."""
_COLUMNS: Final[tuple[str, ...]] = ("heading", "path", "text", "identifiers")
"""The columns of every table but ``tokens: beside``'s, which has the shipped ``FTS_COLUMNS``."""
_WEIGHTS: Final[tuple[float, ...]] = (HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT, IDENTIFIERS_WEIGHT)
"""The shipped weights of ``_COLUMNS``."""
_SEARCH: Final[str] = (
    "SELECT held.chunk, -bm25(entries, {weights}) AS score FROM entries "
    "JOIN held ON held.entry = entries.rowid WHERE entries MATCH ? AND held.version = ? "
    "ORDER BY score DESC, held.chunk_id LIMIT ?"
)
"""Ranks one version's chunks as ExactDocs' ``_SEARCH`` does: global statistics, and ties by
chunk ID."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True)


class Variant(_Model):
    """One variant of the search; every setting left out is the shipped search's."""

    name: str
    """Its name in the report."""
    query: Literal["all", "content"] = "all"
    """``content`` leaves the question's filler (``TERM_HASH_STOP_WORDS``) out of the query."""
    tokens: Literal["indexed", "clean", "split", "beside"] = "indexed"
    """``clean`` indexes the heading, path and text as whole words without a leading dot or a
    trailing full stop or dash (``phrase_words``): ``.safeParse()`` as ``safeparse``. ``split``
    indexes them as the identifiers column is (``identifier_tokens``): each word whole and then
    its parts, ``retryPolicy`` as ``retrypolicy retry policy``. ``beside`` keeps the
    heading, path and text as indexed, for snippets and quoted phrases, and ranks by three more
    columns that hold them split, as ``split`` does (the first three weigh nothing)."""
    proximity: int | None = None
    """Boost the chunks that hold a pair of neighbouring words of the question (filler left out)
    in the heading, path or text: next to each other at 0 (a phrase), else within that many
    tokens (``NEAR``). The pairs' own BM25 score, times ``proximity_weight``, is added to each of
    BM25's chunks. None: no boost."""
    proximity_weight: float = 1.0
    """What the pairs' BM25 score counts for against the terms'; at 1 it is as if the pairs were
    more terms of the query (FTS5's BM25 adds up its phrases)."""
    prefix: Literal["none", "identifiers", "all"] = "none"
    """Match a term as the start of a token too: only a word written as an identifier (with
    ``_``, ``.``, ``-`` inside, a case change, a letter and a digit, or a ``(`` after it), or
    every term of ``PREFIX_MIN`` characters or more."""
    stem: bool = False
    """Stem the tokens with FTS5's ``porter``."""
    weights: tuple[float, ...] | None = None
    """The columns' weights in table order: heading, path, text and identifiers, or with
    ``tokens: beside`` the seven of ``FTS_COLUMNS``; None: the shipped ones."""
    news_weight: float = 1.0
    """What a chunk's BM25 score is multiplied by when its article looks like a blog post, a
    changelog or release notes (``NEWS_PATH``), unless the question asks what changed
    (``CHANGE_WORDS``); 1: no prior."""
    dense: str | None = None
    """A dense ranking read from ``<scores>/<dense>.json``, fused with BM25."""
    fusion: Literal["rrf", "convex"] = "rrf"
    """How the two halves are fused: reciprocal rank fusion, or ``alpha`` times the dense score
    plus the rest times BM25's, each scaled to 0..1 over its own half."""
    rrf_k: int = RRF_K
    """Reciprocal rank fusion's ``k``."""
    alpha: float = 0.5
    """The dense half's weight in a convex fusion."""
    depth: int = RRF_DEPTH
    """How many chunks each half hands to the fusion: BM25's best and the dense ranking's best.
    BM25 alone, and the reranker's candidates, are taken at this depth too."""
    rerank: str | None = None
    """A reranker's scores read from ``<scores>/<rerank>.json``."""
    rerank_top_n: int = 32
    """How many of the best candidates the reranker reorders; the rest keep their order."""
    results: int = 10
    """How many chunks are returned."""
    min_score_ratio: float | None = None
    """Return only the chunks that score at least this share of the first one's score."""
    token_budget: int | None = None
    """Return chunks best first while they fit in this many estimated tokens (always one)."""
    group_by: Literal["article", "chunk"] = "article"
    """How the results are grouped, as the search's own ``group_by``."""

    @model_validator(mode="after")
    def _sound(self) -> Self:
        """Refuse a cut on scores that have no common scale.

        Returns:
            The variant.

        Raises:
            ValueError: A score ratio with a reranker or a fusion, whose scores can be negative.
        """
        if self.min_score_ratio is not None and (self.rerank or self.dense):
            message = f"variant {self.name!r}: min_score_ratio reads BM25's scores only"
            raise ValueError(message)
        if self.weights is not None and len(self.weights) != len(_columns(self.tokens)):
            message = f"variant {self.name!r}: one weight per column of {_columns(self.tokens)}"
            raise ValueError(message)
        return self

    @property
    def budget(self) -> Budget:
        """What it needs: a model for a reranker or a dense ranking, else none."""
        return Budget.LOCAL if self.rerank or self.dense else Budget.NONE


def load_variants(path: Path = VARIANTS_FILE) -> list[Variant]:
    """Read a variants file.

    The first variant is the one the others are tested against, unless ``--against`` names another.

    Args:
        path: The YAML file (``variants: [...]``).

    Returns:
        The variants.
    """
    declared = yaml.safe_load(path.read_text(encoding="utf-8"))["variants"]
    return [Variant.model_validate(v) for v in declared]


class Scores(_Model):
    """What a model said of the candidates, recorded by ``variant_scores.py``."""

    model: str
    """The model's name on the Hub."""
    about: dict[str, str | int | float] = {}
    """How it ran: the device, the window, the text it read, its size."""
    scores: dict[str, dict[str, float]]
    """By case name, then chunk ID: the score; higher is better."""
    latency_ms: dict[str, float] = {}
    """By case name: how long scoring that case's candidates took."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Stored:
    """One stored chunk of one pinned version."""

    project: str
    version: str
    article: str
    chunk: Chunk


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- builds tables lazily
class Index:
    """The corpus as the importer stored it, indexed in process for every variant."""

    chunks: Sequence[Stored]
    """Every chunk of every version, by article and position."""
    entries: Sequence[int]
    """Each chunk's index entry: the chunks of a file that is the same in two versions, or under
    two paths, share one, as ExactDocs stores a blob's chunks once."""
    tables: dict[tuple[str, bool], sqlite3.Connection] = field(default_factory=dict)
    """The FTS5 table of each ``(tokens, stem)`` asked for so far."""

    @classmethod
    def of(cls, stored: Mapping[tuple[str, str], Mapping[str, Sequence[Chunk]]]) -> Self:
        """Index the stored chunks.

        Args:
            stored: Each ``(project, version)``'s chunks by article (``stored_chunks``).

        Returns:
            The index, with no table built yet.
        """
        chunks: list[Stored] = []
        entries: list[int] = []
        seen: dict[tuple[str, int], int] = {}
        for (project, version), articles in stored.items():
            for article, cut in articles.items():
                digest = hashlib.sha256("\0".join(c.content for c in cut).encode()).hexdigest()
                for position, chunk in enumerate(cut):
                    entries.append(seen.setdefault((digest, position), len(seen)))
                    chunks.append(
                        Stored(project=project, version=version, article=article, chunk=chunk)
                    )
        return cls(chunks=chunks, entries=entries)

    def close(self) -> None:
        """Close every table."""
        for table in self.tables.values():
            table.close()

    def _table(self, tokens: str, *, stem: bool) -> sqlite3.Connection:
        """Build, once, the FTS5 table of one way to cut tokens.

        Args:
            tokens: ``Variant.tokens``.
            stem: ``Variant.stem``.

        Returns:
            The database holding ``entries`` and ``held``.
        """
        if (tokens, stem) in self.tables:
            return self.tables[tokens, stem]
        database = sqlite3.connect(":memory:")
        tokenizer = f"porter {TOKENIZER}" if stem else TOKENIZER
        names = _columns(tokens)
        columns = ", ".join(names)
        database.execute(
            f'CREATE VIRTUAL TABLE entries USING fts5({columns}, tokenize="{tokenizer}")'
        )
        database.execute("CREATE TABLE held (version TEXT, entry INTEGER, chunk INTEGER, chunk_id)")
        rows: dict[int, dict[str, object]] = {}
        for at, (stored, entry) in enumerate(zip(self.chunks, self.entries, strict=True)):
            database.execute(
                "INSERT INTO held VALUES (?, ?, ?, ?)",
                (f"{stored.project}/{stored.version}", entry + 1, at, stored.chunk.chunk_id),
            )
            if entry in rows:
                continue
            row = fts_row(entry + 1, stored.chunk.heading_path, stored.chunk.content)
            if tokens == "clean":
                row |= {c: " ".join(phrase_words(str(row[c]))) for c in _COLUMNS[:3]}
            elif tokens == "split":
                row |= {c: identifier_tokens(str(row[c])) for c in _COLUMNS[:3]}
            rows[entry] = row  # `beside`: the shipped row, as `fts_row` writes it
        values = ", ".join(f":{c}" for c in names)
        database.executemany(
            f"INSERT INTO entries (rowid, {columns}) VALUES (:rowid, {values})",  # ruff: ignore[suspicious-sql-string-construction]
            list(rows.values()),
        )
        database.execute("CREATE INDEX held_version ON held (version, entry)")
        self.tables[tokens, stem] = database
        return database

    def bm25(self, variant: Variant, case: GoldenCase) -> list[tuple[int, float]]:
        """Rank the chunks of the case's version by BM25, as the variant searches.

        Args:
            variant: The variant.
            case: The golden case.

        Returns:
            ``(chunk, score)`` of the best ``depth`` chunks, best first.
        """
        match = _match(variant, case.inputs.query)
        if match is None:
            return []
        weights = variant.weights or (
            tuple(w for _, w in FTS_COLUMNS) if variant.tokens == "beside" else _WEIGHTS
        )
        search = _SEARCH.format(weights=", ".join("?" * len(weights)))
        version = f"{case.inputs.project}/{case.inputs.version}"
        with closing(self._table(variant.tokens, stem=variant.stem).cursor()) as cursor:
            found = list(cursor.execute(search, (*weights, match, version, variant.depth)))
            pairs = _pairs(variant, case.inputs.query)
            if pairs is not None and found:
                boost = cursor.execute(search, (*weights, pairs, version, len(self.chunks)))
                found = _boosted(found, dict(boost), variant.proximity_weight)
        if variant.news_weight >= 1.0 or CHANGE_WORDS.search(case.inputs.query):
            return found
        weighed = [
            (
                at,
                score * variant.news_weight if NEWS_PATH.search(self.chunks[at].article) else score,
            )
            for at, score in found
        ]
        return sorted(weighed, key=lambda x: -x[1])


def _quoted(term: str) -> str:
    """Quote a term as an FTS5 string.

    Args:
        term: The term.

    Returns:
        The FTS5 string.
    """
    return '"' + term.replace('"', '""') + '"'


def _identifiers(query: str) -> set[str]:
    """Find the words of a question written as identifiers.

    Args:
        query: The question.

    Returns:
        Each such word whole, as ``identifier_tokens`` writes it.
    """
    found = set()
    for run in phrase_runs(query):
        tokens = identifier_tokens(run).split()
        if tokens and (len(tokens) > 1 or run.startswith(".") or f"{run}(" in query):
            found.add(tokens[0])
    return found


def _columns(tokens: str) -> tuple[str, ...]:
    """Return the columns of the table a ``Variant.tokens`` builds, in order.

    Args:
        tokens: ``Variant.tokens``.

    Returns:
        ``FTS_COLUMNS``' names for ``beside``, else ``_COLUMNS``.
    """
    return tuple(name for name, _ in FTS_COLUMNS) if tokens == "beside" else _COLUMNS


def _boosted(
    found: list[tuple[int, float]], boost: dict[int, float], weight: float
) -> list[tuple[int, float]]:
    """Add the neighbouring words' BM25 score to each chunk's (``Variant.proximity``).

    Args:
        found: ``(chunk, score)``, best first.
        boost: The pairs' score of each chunk that holds one.
        weight: ``Variant.proximity_weight``.

    Returns:
        ``(chunk, score)`` with the boost added, best first.
    """
    return sorted(((at, s + weight * boost.get(at, 0.0)) for at, s in found), key=lambda x: -x[1])


def _match(variant: Variant, query: str) -> str | None:
    """Write the FTS5 query of a question as the variant searches.

    Args:
        variant: The variant (``query``, ``prefix``).
        query: The question.

    Returns:
        The terms OR-ed, each also as a prefix where the variant says so; None when there is
        no term.
    """
    terms = search_terms(query)
    if variant.query == "content":
        terms = [t for t in terms if t not in TERM_HASH_STOP_WORDS] or terms
    if not terms:
        return None
    named = _identifiers(query) if variant.prefix == "identifiers" else set()
    parts = []
    for term in terms:
        parts.append(_quoted(term))
        if term in named or (variant.prefix == "all" and len(term) >= PREFIX_MIN):
            parts.append(f"{_quoted(term)} *")
            if variant.tokens == "indexed":  # the indexed text keeps a leading dot (`.strict`)
                parts.append(f"{_quoted('.' + term)} *")
    return " OR ".join(parts)


def _pairs(variant: Variant, query: str) -> str | None:
    """Write the FTS5 query of the pairs of neighbouring words of a question.

    Args:
        variant: The variant (``proximity``).
        query: The question.

    Returns:
        Each pair of words next to each other in the question, neither of them filler, matched in
        the heading, path or text as a phrase or within ``proximity`` tokens, OR-ed; None when
        the variant asks for none or the question has none.
    """
    if variant.proximity is None:
        return None
    words = phrase_words(query)
    parts = []
    for first, second in pairwise(words):
        if first in TERM_HASH_STOP_WORDS or second in TERM_HASH_STOP_WORDS:
            continue
        # the indexed tokens keep a leading dot and a trailing full stop (`.strict`, `keys.`)
        forms = [
            (head, tail)
            for head in dict.fromkeys((first, f".{first}"))
            for tail in dict.fromkeys((second, f"{second}."))
        ]
        pairs = (
            [_quoted(f"{h} {t}") for h, t in forms]
            if variant.proximity == 0
            else [f"NEAR({_quoted(h)} {_quoted(t)}, {variant.proximity})" for h, t in forms]
        )
        parts.append("{heading path text} : (" + " OR ".join(pairs) + ")")
    return " OR ".join(parts) or None


def _scaled(scores: Mapping[str, float]) -> dict[str, float]:
    """Scale scores to 0..1 over their own list (min-max).

    Args:
        scores: The scores by chunk ID.

    Returns:
        The scaled scores; all 1 when every score is the same.
    """
    low, high = min(scores.values()), max(scores.values())
    return {k: (v - low) / (high - low) if high > low else 1.0 for k, v in scores.items()}


type Order = list[tuple[int, float | None]]
"""Chunks best first, each with its BM25 score, or None once a model reordered them."""


def _fused(variant: Variant, case: GoldenCase, index: Index, found: Order, scores: Scores) -> Order:
    """Fuse BM25's chunks with a dense ranking.

    Args:
        variant: The variant (``fusion``, ``rrf_k``, ``alpha``, ``depth``).
        case: The golden case.
        index: The corpus.
        found: BM25's chunks, best first.
        scores: The dense scores.

    Returns:
        The chunks of either half, best first.
    """
    dense = scores.scores.get(case.name or "", {})
    at_of = {index.chunks[at].chunk.chunk_id: at for at in _version_chunks(index, case)}
    lexical = {index.chunks[at].chunk.chunk_id: s or 0.0 for at, s in found}
    near = [c for c in sorted(dense, key=lambda c: (-dense[c], c)) if c in at_of][: variant.depth]
    if variant.fusion == "rrf":
        halves = [ChunkId(c) for c in lexical], [ChunkId(c) for c in near]
        return [(at_of[f.chunk_id], None) for f in reciprocal_rank_fusion(*halves, variant.rrf_k)]
    words = _scaled(lexical) if lexical else {}
    close = _scaled({c: dense[c] for c in near}) if near else {}

    def fused(chunk: str) -> float:
        """Combine a chunk's two scaled scores.

        Args:
            chunk: The chunk ID.

        Returns:
            ``alpha`` times the dense score plus the rest times BM25's; 0 for a half it is not in.
        """
        return variant.alpha * close.get(chunk, 0.0) + (1 - variant.alpha) * words.get(chunk, 0.0)

    return [
        (at_of[c], None) for c in sorted(words.keys() | close.keys(), key=lambda c: (-fused(c), c))
    ]


def _reranked(
    variant: Variant, case: GoldenCase, index: Index, order: Order, scores: Scores
) -> Order:
    """Reorder the first candidates by a reranker's recorded scores.

    Args:
        variant: The variant (``rerank_top_n``).
        case: The golden case.
        index: The corpus.
        order: The candidates, best first.
        scores: The reranker's scores.

    Returns:
        The first ``rerank_top_n`` by score (those it did not score after them, in order), then
        the rest as they were.
    """
    said = scores.scores.get(case.name or "", {})
    head = order[: variant.rerank_top_n]
    known = [at for at, _ in head if index.chunks[at].chunk.chunk_id in said]
    known.sort(key=lambda at: -said[index.chunks[at].chunk.chunk_id])
    unknown = [at for at, _ in head if index.chunks[at].chunk.chunk_id not in said]
    return [
        (at, None) for at in [*known, *unknown, *(at for at, _ in order[variant.rerank_top_n :])]
    ]


def _cut(variant: Variant, index: Index, order: Order) -> Order:
    """Keep what the variant returns of its ranked chunks.

    Args:
        variant: The variant (``results``, ``min_score_ratio``, ``token_budget``).
        index: The corpus.
        order: The chunks, best first.

    Returns:
        The chunks returned.
    """
    order = order[: variant.results]
    if variant.min_score_ratio is not None and order and order[0][1]:
        floor = variant.min_score_ratio * order[0][1]
        order = [order[0], *[x for x in order[1:] if x[1] is not None and x[1] >= floor]]
    if variant.token_budget is None:
        return order
    kept: Order = []
    spent = 0
    for at, score in order:
        size = estimated_tokens(index.chunks[at].chunk.content)
        if kept and spent + size > variant.token_budget:
            break
        kept.append((at, score))
        spent += size
    return kept


def ranked(variant: Variant, case: GoldenCase, index: Index, scores: Mapping[str, Scores]) -> Order:
    """Run one variant on one case.

    Args:
        variant: The variant.
        case: The golden case.
        index: The corpus.
        scores: The recorded model scores, by file name.

    Returns:
        The chunks it returns, best first.
    """
    order: Order = list(index.bm25(variant, case))
    if variant.dense is not None:
        order = _fused(variant, case, index, order, scores[variant.dense])
    if variant.rerank is not None:
        order = _reranked(variant, case, index, order, scores[variant.rerank])
    return _cut(variant, index, order)


def _version_chunks(index: Index, case: GoldenCase) -> list[int]:
    """List the chunks of the case's version.

    Args:
        index: The corpus.
        case: The golden case.

    Returns:
        Their indexes.
    """
    wanted = (case.inputs.project, case.inputs.version)
    return [at for at, s in enumerate(index.chunks) if (s.project, s.version) == wanted]


def answer_of(variant: Variant, case: GoldenCase, index: Index, order: Order) -> Answer:
    """Turn a variant's chunks into the answer the benchmark scores.

    Args:
        variant: The variant (how it groups).
        case: The golden case.
        index: The corpus.
        order: The chunks returned, best first.

    Returns:
        The hits, grouped by article as ``search_docs`` groups them unless the variant says
        ``chunk``, each with its size.
    """
    stored = [index.chunks[at] for at, _ in order]
    places = (
        article_groups([s.article for s in stored])
        if variant.group_by == "article"
        else [(i, None) for i in range(len(stored))]
    )
    return Answer(
        hits=[
            Hit(
                version=case.inputs.version,
                article=stored[i].article,
                heading_path=list(stored[i].chunk.heading_path),
                chunk_id=stored[i].chunk.chunk_id,
                tokens=estimated_tokens(stored[i].chunk.content),
                group=group,
            )
            for i, group in places
        ]
    )


def run_variant(
    variant: Variant, dataset: RetrievalDataset, index: Index, scores: Mapping[str, Scores]
) -> ConfigResult:
    """Run one variant on every case and score it as the benchmark scores a configuration.

    Args:
        variant: The variant.
        dataset: The cases asked.
        index: The corpus.
        scores: The recorded model scores, by file name.

    Returns:
        Its result, with every case's row; ``unavailable`` when a scores file is missing. The
        latency is the in-process search, plus the reranker's recorded time for the case.
    """
    result = ConfigResult(
        configuration=variant.name,
        chunking=CHUNKING,
        budget=variant.budget,
        mode="bm25" if variant.dense is None else "hybrid",
        rerank=variant.rerank,
        status="ran",
        settings=variant.model_dump(mode="json", exclude_defaults=True),
    )
    if missing := [f for f in (variant.dense, variant.rerank) if f and f not in scores]:
        reason = f"no scores file for {', '.join(missing)} (variant_scores.py writes them)"
        return result.model_copy(update={"status": "unavailable", "reason": reason})
    matches = held_match({s.chunk.chunk_id: frozenset(s.chunk.headings) for s in index.chunks})
    index.bm25(variant, dataset.cases[0])  # build the table outside the timing
    rows = []
    for case in dataset.cases:
        started = time.perf_counter()
        order = ranked(variant, case, index, scores)
        elapsed = (time.perf_counter() - started) * 1000
        if variant.rerank is not None:
            elapsed += scores[variant.rerank].latency_ms.get(case.name or "", 0.0)
        row = row_of(case, answer_of(variant, case, index, order), matches)
        rows.append(row.model_copy(update={"search_ms": elapsed}))
    return result.with_breakdowns(rows)


async def read_corpus(
    projects: Sequence[Project], repos: Mapping[str, Path]
) -> dict[tuple[str, str], dict[str, list[Chunk]]]:
    """Import the corpus at the default chunking and read back what the importer stored.

    Args:
        projects: The projects.
        repos: The cached repository of each.

    Returns:
        Each ``(project, version)``'s chunks by article.
    """
    with tempfile.TemporaryDirectory(prefix="exactdocs-variants-") as tmp:
        container = model_free_container(Path(tmp) / "data")
        async with container.running(jobs=False):
            await import_corpus(container, projects, dict(repos))
            return {
                (p.id, v.name): await stored_chunks(container.engine, p.library, v.name)
                for p in projects
                for v in p.versions
            }


def report_of(
    results: Sequence[ConfigResult], dataset: RetrievalDataset, projects: Sequence[Project]
) -> RetrievalBenchReport:
    """Put the results in the retrieval benchmark's report, each tested against the first.

    Args:
        results: Every variant's result; the first is the default.
        dataset: The cases asked.
        projects: The projects.

    Returns:
        The report; ``recommendations`` names the default every variant was tested against.
    """
    default = results[0]
    picks = [
        Recommendation(
            budget=budget,
            configuration=default.configuration,
            chunking=default.chunking,
            usd_per_1000_questions=0.0,
            reasons=["the shipped search, declared as what every variant is tested against"],
        )
        for budget in (Budget.NONE, Budget.LOCAL)
    ]
    return RetrievalBenchReport(
        golden=fingerprint(dataset),
        cases=len(dataset.cases),
        projects=[p.id for p in projects],
        corpus=[
            {"project": p.id, "version": v.name, "commit": v.commit}
            for p in projects
            for v in p.versions
        ],
        environment=environment(),
        chunkings=[{"name": CHUNKING, "about": "what a new library gets"}],
        results=against_defaults(list(results), picks, DEFAULT_STATS),
        recommendations=picks,
        statistics=DEFAULT_STATS,
    )


def load_scores(folder: Path | None) -> dict[str, Scores]:
    """Read every scores file of a folder.

    Args:
        folder: The folder of ``<name>.json`` files; None for none.

    Returns:
        The scores by file name, without the extension.
    """
    if folder is None or not folder.is_dir():
        return {}
    return {
        path.stem: Scores.model_validate_json(path.read_text("utf-8"))
        for path in sorted(folder.glob("*.json"))
    }


def candidates(
    dataset: RetrievalDataset, index: Index, variant: Variant
) -> list[dict[str, object]]:
    """List what a model would score: each case's best chunks, with their text.

    Args:
        dataset: The cases.
        index: The corpus.
        variant: The variant whose BM25 candidates are listed (the default).

    Returns:
        Per case: its name, its question and its candidates' chunk ID, article, heading path and
        text, best first.
    """
    return [
        {
            "name": case.name,
            "query": case.inputs.query,
            "project": case.inputs.project,
            "version": case.inputs.version,
            "candidates": [
                {
                    "chunk_id": index.chunks[at].chunk.chunk_id,
                    "article": index.chunks[at].article,
                    "heading_path": list(index.chunks[at].chunk.heading_path),
                    "text": index.chunks[at].chunk.content,
                }
                for at, _ in index.bm25(variant, case)
            ],
        }
        for case in dataset.cases
    ]


def corpus_of(dataset: RetrievalDataset, index: Index) -> dict[str, list[dict[str, str | None]]]:
    """List what a dense model would embed: every chunk of the versions asked, and the cases.

    Args:
        dataset: The cases.
        index: The corpus.

    Returns:
        ``cases``: each case's name, question, project and version; ``chunks``: each chunk of
        those versions with its chunk ID, project, version and the text ExactDocs embeds (input
        format 1, without the article title, which the stored chunks do not hold).
    """
    asked = {(c.inputs.project, c.inputs.version) for c in dataset.cases}
    return {
        "cases": [
            {
                "name": c.name or "",
                "query": c.inputs.query,
                "project": c.inputs.project,
                "version": c.inputs.version,
            }
            for c in dataset.cases
        ],
        "chunks": [
            {
                "chunk_id": s.chunk.chunk_id,
                "project": s.project,
                "version": s.version,
                "text": embedding_text(
                    "",
                    EmbeddingSource(
                        article_path=s.article,
                        heading_path=s.chunk.heading_path,
                        content=s.chunk.content,
                    ),
                ),
            }
            for s in index.chunks
            if (s.project, s.version) in asked
        ],
    }


def _parser() -> argparse.ArgumentParser:
    """Build the command line.

    Returns:
        The parser.
    """
    parser = argparse.ArgumentParser(
        prog="retrieval-variants",
        description="Eval-only variants of the default search (docs/evals/retrieval-variants.md).",
    )
    parser.add_argument("--variants", type=Path, default=VARIANTS_FILE, help="the variants file")
    parser.add_argument("--only", default="*", help="comma-separated names or shell patterns")
    parser.add_argument(
        "--against", help="the variant every other is tested against (default: the first)"
    )
    parser.add_argument("--part", choices=PARTS, help="ask one part of the golden set")
    parser.add_argument("--scores", type=Path, help="the folder of recorded model scores")
    parser.add_argument(
        "--candidates",
        type=Path,
        help="also write every case's candidates here, for variant_scores.py to score",
    )
    parser.add_argument(
        "--chunks",
        type=Path,
        help="also write every chunk of the versions asked, for variant_scores.py dense",
    )
    parser.add_argument("--cache-dir", type=Path, default=default_cache_dir())
    parser.add_argument("--offline", action="store_true", help="fetch nothing; use the cache")
    parser.add_argument("--projects", default="", help="comma-separated project IDs (default: all)")
    parser.add_argument("--out", type=Path, default=REPORT_DIR, help="where the report goes")
    parser.add_argument("--corpus", type=Path, default=CORPUS_FILE, help=argparse.SUPPRESS)
    parser.add_argument("--cases", type=Path, default=CASES_DIR, help=argparse.SUPPRESS)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the variants.

    Args:
        argv: The arguments; ``sys.argv`` by default.

    Returns:
        The exit code: 1 when the corpus cannot be fetched, 2 when ``--against`` names no variant.
    """
    args = _parser().parse_args(argv)
    declared = load_variants(args.variants)
    against = [v for v in declared if v.name == (args.against or declared[0].name)]
    if not against:
        sys.stderr.write(f"--against {args.against}: no such variant in {args.variants}\n")
        return 2
    projects = selected(load_corpus(args.corpus), args.projects)
    try:
        repos = {p.id: fetch(p, args.cache_dir, offline=args.offline) for p in projects}
    except RuntimeError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    golden = load_golden(args.cases)
    golden.cases = [c for c in golden.cases if c.inputs.project in {p.id for p in projects}]
    if args.part is not None:
        golden = part_of(golden, args.part, load_split(args.cases.parent / SPLIT_FILE.name))
    patterns = [p.strip() for p in args.only.split(",") if p.strip()]
    picked = against + [
        v
        for v in declared
        if v is not against[0] and any(fnmatch.fnmatchcase(v.name, p) for p in patterns)
    ]
    scores = load_scores(args.scores)
    index = Index.of(asyncio.run(read_corpus(projects, repos)))
    try:
        if args.candidates is not None:
            args.candidates.write_text(json.dumps(candidates(golden, index, declared[0])), "utf-8")
        if args.chunks is not None:
            args.chunks.write_text(json.dumps(corpus_of(golden, index)), "utf-8")
        results = []
        for variant in picked:
            results.append(run_variant(variant, golden, index, scores))
            sys.stderr.write(f"{variant.name}: {results[-1].status}\n")
    finally:
        index.close()
    report = report_of(results, golden, projects).model_copy(update={"part": args.part})
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{REPORT_NAME}.json").write_text(report.model_dump_json(indent=2) + "\n", "utf-8")
    summary = markdown(report).replace("# Retrieval benchmark", "# Retrieval variants", 1)
    (args.out / f"{REPORT_NAME}.md").write_text(summary, encoding="utf-8")
    sys.stdout.write(summary)
    return 0
