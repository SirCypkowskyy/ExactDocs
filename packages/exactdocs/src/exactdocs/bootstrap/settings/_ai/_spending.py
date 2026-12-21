"""AI spend limits and the search rate limit, and the price of a model the price list lacks."""

from pydantic import BaseModel, ConfigDict, Field


class BudgetSettings(BaseModel):
    """Spend limits and the LLM search rate limit (``EXACTDOCS_AI__BUDGETS__*``, ``[ai.budgets]``).

    Unset: no limit. Windows are UTC days and months.
    The instance's limits count every AI call (embedding runs too); per-library and per-user
    limits apply to each library and each account (the API token's or the session's) on its own;
    the embedding limits only to embedding runs. Reaching one skips the LLM step or the rerank
    (the search answers in a cheaper mode and says why) and pauses embedding until the window
    resets. A US dollar limit needs a price for every configured model.
    """

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    daily_usd: float | None = Field(default=None, gt=0)
    """The instance's US dollars per day."""
    monthly_usd: float | None = Field(default=None, gt=0)
    """The instance's US dollars per month."""
    daily_tokens: int | None = Field(default=None, ge=1)
    """The instance's tokens per day."""
    monthly_tokens: int | None = Field(default=None, ge=1)
    """The instance's tokens per month."""
    per_library_daily_usd: float | None = Field(default=None, gt=0)
    """Each library's US dollars per day."""
    per_library_monthly_usd: float | None = Field(default=None, gt=0)
    """Each library's US dollars per month."""
    per_library_daily_tokens: int | None = Field(default=None, ge=1)
    """Each library's tokens per day."""
    per_library_monthly_tokens: int | None = Field(default=None, ge=1)
    """Each library's tokens per month."""
    per_user_daily_usd: float | None = Field(default=None, gt=0)
    """Each account's US dollars per day (a stdio MCP process has none)."""
    per_user_monthly_usd: float | None = Field(default=None, gt=0)
    """Each account's US dollars per month."""
    per_user_daily_tokens: int | None = Field(default=None, ge=1)
    """Each account's tokens per day."""
    per_user_monthly_tokens: int | None = Field(default=None, ge=1)
    """Each account's tokens per month."""
    daily_embedding_usd: float | None = Field(default=None, gt=0)
    """Embedding runs' US dollars per day, instance-wide."""
    monthly_embedding_usd: float | None = Field(default=None, gt=0)
    """Embedding runs' US dollars per month, instance-wide."""
    daily_embedding_tokens: int | None = Field(default=None, ge=1)
    """Embedding runs' tokens per day, instance-wide."""
    monthly_embedding_tokens: int | None = Field(default=None, ge=1)
    """Embedding runs' tokens per month, instance-wide."""
    llm_searches_per_minute: int | None = Field(default=None, ge=1)
    """LLM searches each caller may make per minute (REST, HTTP MCP and stdio alike); more
    answer without the LLM step (`fallback_reason` `llm_rate_limited`). Per server process."""


class PriceSettings(BaseModel):
    """A model's price, for one the bundled price list does not know: ``[ai.prices."p:m"]``."""

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    input_usd_per_mtok: float = Field(ge=0)
    """US dollars per million input tokens."""
    output_usd_per_mtok: float = Field(default=0.0, ge=0)
    """US dollars per million output tokens."""
