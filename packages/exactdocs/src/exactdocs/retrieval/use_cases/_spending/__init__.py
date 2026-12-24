"""Spending: what AI calls cost, the budgets they count against and the ledger read back."""

from exactdocs.retrieval.use_cases._spending._ai_spend import AiSpend
from exactdocs.retrieval.use_cases._spending._entries import (
    embedding_spend,
    estimated_usd,
    spend_entries,
)
from exactdocs.retrieval.use_cases._spending._history import GetSpendHistoryUseCase
from exactdocs.retrieval.use_cases._spending._no_ledger import NoSpendLedger
from exactdocs.retrieval.use_cases._spending._prices import PriceBook
from exactdocs.retrieval.use_cases._spending._span import SpendHistorySpan
from exactdocs.retrieval.use_cases._spending._usage import GetAiUsageUseCase

__all__ = [
    "AiSpend",
    "GetAiUsageUseCase",
    "GetSpendHistoryUseCase",
    "NoSpendLedger",
    "PriceBook",
    "SpendHistorySpan",
    "embedding_spend",
    "estimated_usd",
    "spend_entries",
]
