"""What a model costs, who a call is made for, and what one LLM step runs within."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from exactdocs.retrieval.constants._spending import (
    MICROS_PER_USD,
    SPEND_INSTANCE_ID,
    SPEND_SCOPE_EMBEDDING,
    SPEND_SCOPE_INSTANCE,
    SPEND_SCOPE_LIBRARY,
    SPEND_SCOPE_USER,
    TOKENS_PER_MILLION,
)
from exactdocs.retrieval.models._spend._budgets import Budgets


def model_key(model: str) -> str:
    """Spell a model's name the way the tables keyed by model spell it.

    Args:
        model: The model, as its provider spells it (``Alibaba-NLP/gte-reranker-modernbert-base``,
            ``anthropic/claude-haiku-5.5``, ``claude-haiku-5-5``).

    Returns:
        Its name without an ``org/`` prefix, in lower case, with ``.`` as ``-``
        (``claude-haiku-5-5``), so providers' spellings of one model meet.
    """
    return model.rsplit("/", 1)[-1].lower().replace(".", "-")


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelPrice:
    """What a model costs, in US dollars per million tokens."""

    input_usd_per_million: float
    """Tokens sent."""
    output_usd_per_million: float = 0.0
    """Tokens received."""

    def usd_micros(self, input_tokens: int, output_tokens: int = 0) -> int:
        """Price some tokens in millionths of a US dollar.

        Args:
            input_tokens: Tokens sent.
            output_tokens: Tokens received.

        Returns:
            The price, rounded to a whole millionth.
        """
        usd = (
            input_tokens * self.input_usd_per_million + output_tokens * self.output_usd_per_million
        ) / TOKENS_PER_MILLION
        return round(usd * MICROS_PER_USD)


@dataclass(frozen=True, slots=True, kw_only=True)
class AiCaller:
    """Who an AI call is made for: the scopes it counts to and its rate limit key."""

    library: str
    """The library searched or embedded."""
    user: str | None = None
    """The account (an API token's or a session's); ``None`` for a stdio MCP process."""
    also: tuple[str, ...] = ()
    """Further libraries the call reads and counts to (an agentic answer over several, #428):
    each is charged the whole call, so each library's budget bounds it."""

    def scopes(self) -> tuple[tuple[str, str], ...]:
        """Name the ledger scopes an LLM or a rerank call counts to.

        Returns:
            (kind, ID) of the instance, the library (and each of ``also``) and, with an account,
            the user.
        """
        libraries = dict.fromkeys([self.library, *self.also])
        scopes = [
            (SPEND_SCOPE_INSTANCE, SPEND_INSTANCE_ID),
            *((SPEND_SCOPE_LIBRARY, library) for library in libraries),
        ]
        if self.user is not None:
            scopes.append((SPEND_SCOPE_USER, self.user))
        return tuple(scopes)

    def embedding_scopes(self) -> tuple[tuple[str, str], ...]:
        """Name the ledger scopes an embedding batch counts to (never a user's).

        Returns:
            (kind, ID) of the embedding budget, the instance and the library.
        """
        return (
            (SPEND_SCOPE_EMBEDDING, SPEND_INSTANCE_ID),
            (SPEND_SCOPE_INSTANCE, SPEND_INSTANCE_ID),
            (SPEND_SCOPE_LIBRARY, self.library),
        )

    @property
    def rate_key(self) -> str:
        """Whose LLM searches per minute are counted together.

        Returns:
            The account ID; empty for callers without one (one stdio process).
        """
        return self.user or ""


@dataclass(frozen=True, slots=True, kw_only=True)
class LlmStep:
    """What one LLM step (HyDE) runs for, and the budgets it runs within (#95)."""

    caller: AiCaller
    """The library and the account it counts to."""
    budgets: Budgets
    """The limits its spend is checked against, as ``AiSpend.budgets_for`` gives them."""
    price: ModelPrice | None
    """The model's price as the price book has it; ``None``: the bundled price list."""
    clock: Callable[[], datetime]
    """Decides the UTC windows its spend lands in."""
