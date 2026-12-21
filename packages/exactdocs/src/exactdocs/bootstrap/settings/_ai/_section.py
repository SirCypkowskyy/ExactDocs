"""The [ai] section: providers, roles, modes and spending together."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from exactdocs.bootstrap.settings._ai._modes import (
    AgenticCacheSettings,
    AgenticSettings,
    HydeSettings,
    ModeRuleSettings,
)
from exactdocs.bootstrap.settings._ai._providers import ProviderSettings
from exactdocs.bootstrap.settings._ai._roles import (
    ChatRoleSettings,
    EmbeddingRoleSettings,
    JudgeSettings,
    RerankerSettings,
)
from exactdocs.bootstrap.settings._ai._spending import BudgetSettings, PriceSettings
from exactdocs.retrieval.models import RerankWith, RetrievalMode


class AiSettings(BaseModel):
    """The ``ai`` section: AI retrieval, read from ``EXACTDOCS_AI__<FIELD>`` variables."""

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True)

    mode: RetrievalMode | None = None
    """`EXACTDOCS_AI__MODE`: the retrieval mode of every search that names none, for libraries
    without their own and accounts without their own: `bm25`, `vector`, `hybrid`, `hybrid_hyde`
    or `agentic`. Unset (or
    `auto`): the best default mode the configured models allow: BM25 until the eval suite makes
    another mode a
    default (docs/evals/gates.md). A mode whose model is not configured falls back to
    the best one, and the results say so (`fallback_reason` `mode_unavailable`).
    """

    mode_rules: ModeRuleSettings = Field(default_factory=ModeRuleSettings)
    """Which modes each account role and group may use (`[ai.mode_rules]`); none by default, so
    every account may use every mode."""
    providers: dict[str, ProviderSettings] = Field(default_factory=dict)
    """Named provider profiles (`EXACTDOCS_AI__PROVIDERS__<NAME>__...`); read-only over REST."""
    embedding: EmbeddingRoleSettings = Field(default_factory=EmbeddingRoleSettings)
    """The embedding role, instance-wide only (`EXACTDOCS_AI__EMBEDDING__MODEL`)."""
    reranker: RerankerSettings = Field(default_factory=RerankerSettings)
    """The reranker role (`EXACTDOCS_AI__RERANKER__MODEL`, `__TOP_N`, `__TIMEOUT`)."""
    llm: ChatRoleSettings = Field(default_factory=ChatRoleSettings)
    """The LLM role (`EXACTDOCS_AI__LLM__MODEL`, `__THINKING`)."""
    judge: JudgeSettings = Field(default_factory=JudgeSettings)
    """The judge role (`EXACTDOCS_AI__JUDGE__MODEL`, `__TIMEOUT`, `__THINKING`); the LLM role
    when unset."""
    rerank_with: RerankWith = RerankWith.CROSS_ENCODER
    """`EXACTDOCS_AI__RERANK_WITH`: what reranks the searches of libraries without their own
    choice: `cross_encoder` (the `reranker` role, the default: cheaper) or `judge` (the `judge`
    role, else the `llm` role: an LLM rates every candidate in one call, or a decision model on
    a `system-one` profile gives each a probability in one call; both counted against the
    budgets). The judge reranks only when chosen; chosen without a judge, the cross-encoder
    reranks when there is one."""
    hyde: HydeSettings = Field(default_factory=HydeSettings)
    """HyDE's cache (`EXACTDOCS_AI__HYDE__CACHE_TTL`)."""
    budgets: BudgetSettings = Field(default_factory=BudgetSettings)
    """Spend limits and the LLM search rate limit (`EXACTDOCS_AI__BUDGETS__...`)."""
    agentic: AgenticSettings = Field(default_factory=AgenticSettings)
    """The agentic mode's limits per search (`EXACTDOCS_AI__AGENTIC__MAX_TOOL_CALLS`, ...)."""
    agentic_cache: AgenticCacheSettings = Field(default_factory=AgenticCacheSettings)
    """The agentic answer cache (`EXACTDOCS_AI__AGENTIC_CACHE__THRESHOLD`, `__TTL`, `__ENABLED`)."""
    prices: dict[str, PriceSettings] = Field(default_factory=dict)
    """Prices by `<profile>:<model>`, overriding the bundled list (`[ai.prices."corp:m"]`)."""
    use_instance_proxy: bool = False
    """`EXACTDOCS_AI__USE_INSTANCE_PROXY`: a profile without a `proxy` of its own calls its
    provider (and Entra ID) through the instance's outbound proxy (`HTTPS_PROXY`, `NO_PROXY` or
    `EXACTDOCS_HTTPS_PROXY`...) instead of directly. Off by default: a profile's traffic goes
    where its own settings say, and a proxy set in the environment for git does not reroute it.
    A profile's own `proxy` always wins; the CA bundle applies either way."""

    @field_validator("mode", mode="before")
    @classmethod
    def _mode_any_case(cls, value: object) -> object:
        """Read the mode in any letter case; blank and ``auto`` count as unset.

        Args:
            value: The raw setting.

        Returns:
            The mode name in lower case, or ``None``.
        """
        if isinstance(value, str):
            name = value.strip().lower()
            return None if name in {"", "auto"} else name
        return value
