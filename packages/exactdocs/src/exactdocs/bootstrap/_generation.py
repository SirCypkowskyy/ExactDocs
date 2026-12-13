"""Give retrieval's AI calls one spend ledger and the right cache access for this process."""

from dataclasses import dataclass
from typing import Self

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.ai_answerer import PydanticAiAnswerer
from exactdocs.retrieval.adapters.driven.ai_explorer import PydanticAiExplorer
from exactdocs.retrieval.adapters.driven.ai_hyde import PydanticAiHypotheticalAnswers
from exactdocs.retrieval.adapters.driven.ai_judge import PydanticAiCandidateJudge
from exactdocs.retrieval.adapters.driven.genai_prices import GenaiPrices
from exactdocs.retrieval.adapters.driven.memory import (
    InMemoryCallRates,
    ReadOnlyAgentAnswerCache,
    ReadOnlyHypothesisCache,
    ReadOnlySpendLedger,
)
from exactdocs.retrieval.adapters.driven.sqlite import (
    SqliteAgentAnswerCache,
    SqliteHypothesisCache,
    SqliteSpendLedger,
)
from exactdocs.retrieval.ports.driven import (
    AgentAnswerCache,
    Answerer,
    CallRates,
    CandidateJudge,
    Explorer,
    HypotheticalAnswerCache,
    HypotheticalAnswers,
    Prices,
    SpendLedger,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Generation:
    """Generation adapters and the state they share."""

    spend: SpendLedger
    """Tracks model spend, including the judge and HyDE calls."""
    prices: Prices
    """Prices for the spend ledger."""
    call_rates: CallRates
    """Per-process limits on model calls."""
    hypotheses: HypotheticalAnswerCache
    """Cached hypothetical answers."""
    answers: AgentAnswerCache
    """Cached agent answers."""
    judge: CandidateJudge
    """Judges retrieved candidates."""
    hyde: HypotheticalAnswers
    """Generates hypothetical answers."""
    explorer: Explorer
    """Chooses articles to read."""
    answerer: Answerer
    """Answers from the articles read."""

    @classmethod
    def build(
        cls, engine: AsyncEngine, *, read_only: bool, spend_engine: AsyncEngine | None
    ) -> Self:
        """Keep read-only cache writes in memory and allow a separate spend writer.

        Args:
            engine: The primary database.
            read_only: Whether to keep writes off the primary connection.
            spend_engine: Optional ledger writer for read-only mode.

        Returns:
            The adapters for this process.
        """
        spend: SpendLedger = SqliteSpendLedger(engine=engine)
        hypotheses: HypotheticalAnswerCache = SqliteHypothesisCache(engine=engine)
        answers: AgentAnswerCache = SqliteAgentAnswerCache(engine=engine)
        if read_only:
            writer = None if spend_engine is None else SqliteSpendLedger(engine=spend_engine)
            spend = ReadOnlySpendLedger(shared=spend, writer=writer)
            hypotheses = ReadOnlyHypothesisCache(shared=hypotheses)
            answers = ReadOnlyAgentAnswerCache(shared=answers)
        return cls(
            spend=spend,
            prices=GenaiPrices(),
            call_rates=InMemoryCallRates(),
            hypotheses=hypotheses,
            answers=answers,
            judge=PydanticAiCandidateJudge(ledger=spend),
            hyde=PydanticAiHypotheticalAnswers(ledger=spend),
            explorer=PydanticAiExplorer(),
            answerer=PydanticAiAnswerer(),
        )
