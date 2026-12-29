"""How a search ran: its steps, the models that ran them, and how much of the index it stood on."""

import operator
from typing import Self

from pydantic import Field

from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.dtos._search._steps import model_of
from exactdocs.retrieval.models import (
    FallbackReason,
    ModeChoice,
    ModeSource,
    RerankWith,
    RetrievalMode,
    RetrievalStep,
)


class CoverageOut(Dto):
    """How much of the index the answer stands on."""

    candidates: int
    """Lower bound: matching chunks the search looked at, also those it left out (bare headings,
    repeated texts). It may rank deeper than `limit` to replace them or for a reranker, so this
    can exceed `limit` + 1 (`hybrid`: the chunks of its BM25 and vector halves, each counted
    once)."""
    reranked: int
    """Of those, how many a reranker reordered (0 when it failed or timed out)."""
    complete: bool
    """False when more matches exist than `limit` allowed."""


class RetrievalStepOut(Dto):
    """One thing a search did, with the model that did it."""

    step: RetrievalStep
    """`full_text` (the full-text index, BM25), `vectors` (nearest chunks by embedding), `fusion`
    (both rankings fused), `hyde` (an LLM wrote a hypothetical answer to search the vectors
    with), `explorer` (an LLM agent browsed the version and picked the chunks), `answer_cache`
    (a cached agentic answer: no agent ran), `rerank` (a cross-encoder reordered the best
    candidates) or `judge` (an LLM judge did)."""
    model: str | None = Field(default=None, exclude_if=operator.not_)
    """The model that ran the step, as its provider names it; absent when no model did."""


class RetrievalOut(Dto):
    """How a search ran: the mode, who chose it, what ran, and why a cheaper mode answered."""

    mode: RetrievalMode
    """The mode that answered."""
    source: ModeSource
    """Who chose the mode the search set out to run (`wanted` if present, else `mode`): `call`
    (the `mode` argument), `account` (the default the account searching chose for itself),
    `library` (the library's setting), `instance` (the instance's) or `default` (nobody: the
    best mode that can run). A setting the account may not use is skipped: `wanted` names it
    and `fallback` says `mode_not_allowed`."""
    steps: list[RetrievalStepOut]
    """What ran, in order, each with its model."""
    wanted: RetrievalMode | None = Field(default=None, exclude_if=operator.not_)
    """The mode the search set out to run, when a cheaper one answered; absent otherwise."""
    fallback_reason: FallbackReason | None = Field(default=None, exclude_if=operator.not_)
    """Why a cheaper mode answered than `wanted`, or why nothing reranked (`reranker_timeout`,
    `reranker_failed`); absent when the search ran as chosen."""
    weak_match: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    """True when the reranker's best score is under the threshold measured for it: the version's
    docs may not answer the query, so check the results before relying on them. False when the
    best match clears it. Absent when nothing reranked or the reranker has no measured
    threshold: then nothing is known either way."""

    @classmethod
    def of(
        cls,
        choice: ModeChoice,
        mode: RetrievalMode,
        *,
        reason: FallbackReason | None,
        cache_hit: bool = False,
        reranked: bool = False,
        weak_match: bool | None = None,
    ) -> Self:
        """Report a search from the choice it ran with and what answered.

        Args:
            choice: The mode chosen, who chose it and the models of the library's roles.
            mode: The mode that answered.
            reason: Why a cheaper mode answered or nothing reranked, if so.
            cache_hit: The agentic answer cache answered: no agent ran.
            reranked: A reranker reordered candidates.
            weak_match: Whether the reranker's best score is under its threshold, if measured.

        Returns:
            The report.
        """
        steps = [RetrievalStep.ANSWER_CACHE] if cache_hit else list(mode.steps)
        ran = [RetrievalStepOut(step=s, model=model_of(choice, s)) for s in steps]
        if reranked and choice.reranker is None:  # a backend's own reranker: no role of ours
            ran.append(RetrievalStepOut(step=RetrievalStep.RERANK))
        elif reranked:
            judged = choice.reranker is RerankWith.JUDGE
            step = RetrievalStep.JUDGE if judged else RetrievalStep.RERANK
            ran.append(RetrievalStepOut(step=step, model=model_of(choice, step)))
        wanted = choice.wanted or choice.mode
        return cls(
            mode=mode,
            source=choice.source,
            steps=ran,
            wanted=None if wanted is mode else wanted,
            fallback_reason=reason,
            weak_match=weak_match,
        )
