"""Record what AI calls spend and hold them to the budgets and the LLM search rate limit."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._spending import FREE_PROFILE_KINDS
from exactdocs.retrieval.errors import AiBudgetReachedError
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import (
    AiCaller,
    BudgetLimit,
    Budgets,
    FallbackReason,
    LibraryAi,
    ModelRef,
    ReachedBudget,
    SpendWindow,
)
from exactdocs.retrieval.ports.driven import CallRates, LibraryModes, SpendLedger
from exactdocs.retrieval.use_cases._spending._entries import spend_entries
from exactdocs.retrieval.use_cases._spending._prices import PriceBook
from exactdocs_kernel import Clock, SystemClock


@dataclass(frozen=True, slots=True, kw_only=True)
class AiSpend:
    """Records what AI calls spend and enforces the budgets and the LLM search rate limit.

    One ledger for everything (docs/decisions/ai-retrieval/cost.md, *Cost and budgets*): LLM agents
    write to it through the harness ``SpendLimits`` (its ``BatchSpendStore`` adapter), the
    embedding job and rerank calls through ``record``. Every check runs before the call or batch,
    so a burst can overshoot by the calls already in flight. A limit never fails a search: it
    skips the step, and the result says why.
    """

    ledger: SpendLedger
    """The ``retrieval_ai_spend`` rows."""
    budgets: Budgets = field(default_factory=Budgets)
    """The limits; none by default."""
    rates: CallRates | None = None
    """Counts LLM searches per caller; without it they are not rate limited."""
    prices: PriceBook = field(default_factory=PriceBook)
    """Prices what is recorded."""
    clock: Clock = field(default_factory=SystemClock)
    """Decides the UTC windows."""
    library_modes: LibraryModes | None = None
    """Each library's own budgets; without it only the instance's limits apply."""

    async def own_budgets(self, library: str) -> tuple[BudgetLimit, ...]:
        """Read a library's own budgets.

        Args:
            library: The library ID, any letter case.

        Returns:
            Its budgets; none without ``library_modes``.
        """
        if self.library_modes is None:
            return ()
        return (await self.library_modes.ai_of(library)).budgets

    async def all_own_budgets(self) -> Mapping[str, tuple[BudgetLimit, ...]]:
        """Read every library's own budgets at once.

        Returns:
            Each library's budgets that has some, by case-folded ID; none without
            ``library_modes``.
        """
        return {} if self.library_modes is None else await self.library_modes.budgets()

    async def limits_for(
        self, scopes: Sequence[tuple[SpendScope, str]], own: Sequence[BudgetLimit] | None = None
    ) -> Budgets:
        """Find the limits a call that counts to these scopes is checked against.

        Args:
            scopes: (kind, ID) of each scope a call would count to.
            own: The library's own budgets as already read; ``None`` reads them.

        Returns:
            The instance's limits, with the library's own applied where they are tighter.
        """
        if own is None:
            library = next((i for kind, i in scopes if kind == SpendScope.LIBRARY), None)
            own = () if library is None else await self.own_budgets(library)
        return self.budgets.for_library(own)

    async def reached(
        self, scopes: Sequence[tuple[SpendScope, str]], own: Sequence[BudgetLimit] | None = None
    ) -> ReachedBudget | None:
        """Find a limit one of these scopes has used up now.

        Args:
            scopes: (kind, ID) of each scope a call would count to.
            own: The library's own budgets as already read; ``None`` reads them.

        Returns:
            The limit, or ``None`` when the call may be made.
        """
        now = self.clock.now()
        budgets = await self.limits_for(scopes, own)
        keys = budgets.keys(scopes, now)
        if not keys:
            return None
        return budgets.reached(scopes, await self.ledger.get(keys), now)

    def budgets_for(self, ai: LibraryAi) -> Budgets:
        """Give the budgets an LLM step of a library runs within (``agent_limits``).

        The tighter of the library's own limits and the instance's apply, so the harness check
        inside the agent (HyDE's writer, the agentic explorer) sees the same limits as
        ``llm_step`` before it.

        Args:
            ai: The library's overrides, as read for the search.

        Returns:
            The instance's limits, with the library's own applied where they are tighter.
        """
        return self.budgets.for_library(ai.budgets)

    async def llm_step(
        self, caller: AiCaller, own: Sequence[BudgetLimit] | None = None
    ) -> FallbackReason | None:
        """Decide whether a search may run its LLM step now (and count it if so).

        Args:
            caller: The library and the account searching.
            own: The library's own budgets as already read; ``None`` reads them.

        Returns:
            ``llm_budget_reached`` or ``llm_rate_limited`` when the step must be skipped, else
            ``None``. A search refused for its budget is not counted against the rate limit.
        """
        if await self.reached(caller.scopes(), own) is not None:
            return FallbackReason.LLM_BUDGET_REACHED
        limit = self.budgets.llm_searches_per_minute
        if (
            limit is not None
            and self.rates is not None
            and not await self.rates.allow(caller.rate_key, limit, self.clock.now())
        ):
            return FallbackReason.LLM_RATE_LIMITED
        return None

    async def paid_call(
        self, caller: AiCaller, own: Sequence[BudgetLimit] | None = None
    ) -> FallbackReason | None:
        """Decide whether a paid call that is not an LLM search (a rerank) may be made now.

        Args:
            caller: The library and the account searching.
            own: The library's own budgets as already read; ``None`` reads them.

        Returns:
            ``llm_budget_reached`` when a limit is used up, else ``None``.
        """
        if await self.reached(caller.scopes(), own) is not None:
            return FallbackReason.LLM_BUDGET_REACHED
        return None

    async def embedding_batch(self, library: str) -> None:
        """Refuse the next embedding batch of a library if a budget it counts to is used up.

        Args:
            library: The library being embedded.

        Raises:
            AiBudgetReachedError: The embedding, instance or library budget is used up; the job
                stops and is queued again when the window resets.
        """
        reached = await self.reached(AiCaller(library=library).embedding_scopes())
        if reached is not None:
            limit = reached.limit
            period = "daily" if limit.window is SpendWindow.DAY else "monthly"
            what = f"the {period} {limit.scope_kind} budget"
            raise AiBudgetReachedError(what, reached.resets_at)

    async def record(
        self,
        scopes: Sequence[tuple[SpendScope, str]],
        *,
        ref: ModelRef,
        profile_kind: str,
        input_tokens: int,
        output_tokens: int = 0,
        requests: int = 1,
    ) -> None:
        """Record a call that ran outside an agent (a rerank, a query embedding).

        A ``local`` model's tokens are recorded as ``local_tokens``: shown in the usage, never
        counted toward a token budget.

        Args:
            scopes: (kind, ID) of each scope it counts to.
            ref: The model called.
            profile_kind: Its profile's kind.
            input_tokens: Tokens the provider reported sending.
            output_tokens: Tokens it reported receiving.
            requests: Calls made.
        """
        await self.ledger.add(
            spend_entries(
                self.clock.now(),
                scopes,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                requests=requests,
                price=self.prices.price(ref, profile_kind),
                local=profile_kind in FREE_PROFILE_KINDS,
            )
        )
