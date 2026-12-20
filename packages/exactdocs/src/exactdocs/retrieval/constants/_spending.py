"""Embedding jobs and what AI calls cost: batches, spend scopes, budgets, prices, harness keys."""

from typing import Final

from exactdocs.retrieval.constants._queries import CHARS_PER_TOKEN

DEFAULT_EMBEDDING_BATCH: Final[int] = 64
"""Chunks per embedding call and per durable step of an ``embed`` job (``batch_size``)."""
MAX_EMBEDDING_BATCH: Final[int] = 2048
"""The most chunks one embedding call may carry (OpenAI's limit of inputs per request)."""
HEADING_SEPARATOR: Final[str] = " > "
"""Joins a chunk's heading path in the text it is embedded from (input format 1)."""
NO_VECTOR_STORE: Final[str] = "this instance has no vector store, so nothing is embedded"
"""Why an instance without a vector store embeds nothing."""
DIMENSIONS_PROBE: Final[str] = "ExactDocs embedding dimensions"
"""The fixed text embedded once to learn a model's dimensions when none are configured: no
library text, so it may be sent before any library is known to have AI on."""
SPEND_SCOPE_INSTANCE: Final[str] = "instance"
"""The ledger scope kind of what the whole instance spends (docs/decisions/ai-retrieval/cost.md)."""
SPEND_INSTANCE_ID: Final[str] = ""
"""The scope ID of the instance's rows: there is one instance."""
SPEND_SCOPE_LIBRARY: Final[str] = "library"
"""The ledger scope kind of what one library spends; its scope ID is the library ID."""
SPEND_SCOPE_USER: Final[str] = "user"
"""The ledger scope kind of what one account spends (the API token's or the session's); its
scope ID is the account ID. A stdio MCP process has no account: it counts to instance and
library only."""
SPEND_SCOPE_EMBEDDING: Final[str] = "embedding"
"""The ledger scope kind of what embedding runs spend, instance-wide (the separate embedding
budget); its scope ID is ``SPEND_INSTANCE_ID``. Embedding runs count to the instance's and the
library's rows as well."""
SPEND_SCOPE_KINDS: Final[frozenset[str]] = frozenset(
    {SPEND_SCOPE_INSTANCE, SPEND_SCOPE_LIBRARY, SPEND_SCOPE_USER, SPEND_SCOPE_EMBEDDING}
)
"""Every scope kind of the ledger, the first part of its row key."""
MONTHS_PER_YEAR: Final[int] = 12
"""December is the last month: the month window after it starts in January."""
SPEND_INSTANCE_WIDE_KINDS: Final[frozenset[str]] = frozenset(
    {SPEND_SCOPE_INSTANCE, SPEND_SCOPE_EMBEDDING}
)
"""The scope kinds with one row per window, whose scope ID is ``SPEND_INSTANCE_ID``; the others
(``library``, ``user``) have one per library or account."""
SPEND_HISTORY_MAX_DAYS: Final[int] = 366
"""The most days one spend history shows (a leap year's worth); a longer range is refused."""
SPEND_HISTORY_MAX_MONTHS: Final[int] = 60
"""The most months one spend history shows (five years); a longer range is refused."""
SPEND_HISTORY_BEFORE_YEAR_ONE: Final[str] = "it would start before year 1"
"""Why a spend history whose default start is before the first day there is is refused."""
SPEND_HISTORY_DEFAULT_DAYS: Final[int] = 30
"""Days a daily spend history shows when it is not told where to start: today and the 29 before."""
SPEND_HISTORY_DEFAULT_MONTHS: Final[int] = 12
"""Months a monthly spend history shows when it is not told where to start: this month and the
11 before."""
BUDGET_WITHOUT_CEILING: Final[str] = "a budget needs a US dollar or a token ceiling"
"""Why a budget with neither ceiling is refused (it would limit nothing)."""
BUDGET_NOT_POSITIVE: Final[str] = "a budget ceiling must be positive"
"""Why a ceiling of zero or less is refused (unset it for no limit)."""
RATE_LIMIT_BELOW_ONE: Final[str] = "llm_searches_per_minute must be at least 1"
"""Why a rate limit below one is refused (unset it for no limit)."""
LIBRARY_BUDGET_NOT_LIBRARY: Final[str] = "a library's own budget must limit the library scope"
"""Why a library override that limits another scope kind is refused."""
LIBRARY_BUDGET_TWICE: Final[str] = "a library has at most one own budget per window"
"""Why two own budgets of a library for the same window are refused."""
BUDGET_WINDOW_PREFIX: Final[dict[str, str]] = {"day": "daily", "month": "monthly"}
"""The word a budget setting or column of a spend window starts with (``daily_usd``)."""
RATE_WINDOW_SECONDS: Final[float] = 60.0
"""The sliding window of the LLM searches-per-minute limit."""
SPEND_COUNTERS: Final[tuple[str, ...]] = (
    "input_tokens",
    "output_tokens",
    "requests",
    "usd_micros",
    "unpriced",
    "local_tokens",
)
"""The columns of a ledger row an addition sums."""
REPLAY_RETAIN_DAYS: Final[int] = 2
"""Replay tokens of day windows older than this many days are dropped: those days are over."""
FREE_PROFILE_KINDS: Final[frozenset[str]] = frozenset({"local"})
"""Kinds whose models cost nothing (in-process models): priced at zero, their tokens recorded
(``local_tokens``) but never counted toward a token budget, and never checked against one (#284)."""
LLM_REQUEST_LIMIT: Final[int] = 8
"""The most model requests one LLM step (HyDE, judge, an agentic search) may make
(pydantic-ai ``UsageLimits.request_limit``)."""
LLM_TOKEN_LIMIT: Final[int] = 60_000
"""The most input and output tokens one LLM step may use (``UsageLimits.total_tokens_limit``)."""
MICROS_PER_USD: Final[int] = 1_000_000
"""The ledger keeps US dollars as whole millionths, so atomic additions stay exact."""
TOKENS_PER_MILLION: Final[int] = 1_000_000
"""Prices are per million tokens."""
ESTIMATE_NOTE: Final[str] = (
    f"An estimate: tokens are counted as {CHARS_PER_TOKEN} characters per token, never by the "
    "model's tokenizer, and the price is the bundled price list's."
)
"""What ``exactdocs ai estimate`` and its REST route say about their numbers."""
TRANSIENT_STATUSES: Final[frozenset[int]] = frozenset({408, 409, 425, 429})
"""HTTP statuses below 500 an embedding call may succeed after: timeouts and rate limits."""
SERVER_ERROR: Final[int] = 500
"""From here on a provider's answer is its own failure, which may pass."""
MAX_EMBEDDING_ERROR: Final[int] = 200
"""Longest provider error text kept in a failed embedding job (keys are never in it)."""
PRICE_PROVIDERS: Final[dict[str, str]] = {
    "openai": "openai",
    "azure": "azure",
    "google": "google",
    "google-vertex": "google",
    "openrouter": "openrouter",
    "system-one": "typesafe",
}
"""The ``genai-prices`` provider of each profile kind that has one of its own. A ``system-one``
profile is priced when its model is one of TypeSafe's (Jev); any other decision model is
unpriced."""
FALLBACK_PRICE_PROVIDER: Final[str] = "openai"
"""Where a gateway's model is looked up last: gateways mostly serve OpenAI's embedding models
under their own names."""
GATEWAY_PRICE_KINDS: Final[frozenset[str]] = frozenset({"openai-compatible", "litellm"})
"""Kinds whose models are looked up in ``FALLBACK_PRICE_PROVIDER``'s list too. Never a model the
instance runs itself (``ollama``, ``vllm``, ``local``): those stay unpriced."""
HARNESS_KEY_SEPARATOR: Final[str] = "|"
"""Joins the parts of a harness ``SpendEntry.key``: ``<name>|<window>|<scope>|<bucket>``
(pydantic-ai-harness 0.73.0; a contract test pins it)."""
HARNESS_KEY_PARTS: Final[int] = 4
"""A harness key has a budget name, a window, a scope and a bucket."""
HARNESS_ANY_SCOPE: Final[str] = "*"
"""The scope part of a harness key of a budget without a scope: our instance-wide kinds."""
HARNESS_MONTH_BUCKET: Final[str] = r"\d{4}-\d{2}"
"""A month window's bucket in a harness key: ``YYYY-MM``."""
INSTANCE_WIDE_KINDS: Final[frozenset[str]] = frozenset({"instance", "embedding"})
"""Scope kinds with one scope for the whole instance, unscoped in the harness."""
