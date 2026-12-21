"""This month's AI usage of every scope, set against its budgets."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime

from exactdocs.retrieval.constants._spending import (
    SPEND_INSTANCE_ID,
    SPEND_SCOPE_EMBEDDING,
    SPEND_SCOPE_INSTANCE,
    SPEND_SCOPE_LIBRARY,
)
from exactdocs.retrieval.dtos import AiUsageOut, BudgetOut, ScopeUsageOut, SpentOut
from exactdocs.retrieval.models import BudgetLimit, SpendEntry, SpendKey, SpendWindow
from exactdocs.retrieval.use_cases._spending._ai_spend import AiSpend


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAiUsageUseCase:
    """Implements ``ports.driving.GetAiUsage``."""

    spend: AiSpend
    """The ledger and the budgets."""

    async def __call__(self) -> AiUsageOut:
        """Read this month's rows and set each scope's budgets against them.

        Returns:
            The instance and the embedding budget, then every library and user, by ID.
        """
        now = self.spend.clock.now()
        month = SpendWindow.MONTH.start(now)
        today = SpendWindow.DAY.start(now)
        rows = {row.key: row for row in await self.spend.ledger.since(month)}
        own = await self.spend.all_own_budgets()  # every library's, in one read
        spenders = {(k.scope_kind, k.scope_id) for k in rows}
        spent_libraries = {i.casefold() for kind, i in spenders if kind == SPEND_SCOPE_LIBRARY}
        # A library with budgets of its own is listed even before it spends anything.
        spenders |= {(SPEND_SCOPE_LIBRARY, i) for i in own if i not in spent_libraries}
        scopes: dict[tuple[str, str], None] = {
            (SPEND_SCOPE_INSTANCE, SPEND_INSTANCE_ID): None,
            (SPEND_SCOPE_EMBEDDING, SPEND_INSTANCE_ID): None,
        }
        for scope in sorted(spenders):
            scopes.setdefault(scope, None)
        return AiUsageOut(
            at=now,
            llm_searches_per_minute=self.spend.budgets.llm_searches_per_minute,
            scopes=[
                self._scope(kind, scope_id, rows, today, month, now, own)
                for kind, scope_id in scopes
            ],
        )

    def _scope(
        self,
        kind: str,
        scope_id: str,
        rows: Mapping[SpendKey, SpendEntry],
        today: date,
        month: date,
        now: datetime,
        own: Mapping[str, tuple[BudgetLimit, ...]],
    ) -> ScopeUsageOut:
        """Show one scope.

        Args:
            kind: The scope kind.
            scope_id: The scope ID.
            rows: This month's rows.
            today: Today's window start.
            month: This month's window start.
            now: When the rows were read.
            own: Every library's own budgets, by case-folded library ID.

        Returns:
            Its spend today and this month, and its budgets (a library's own applied, and shown
            where the instance's lower limit applies instead).
        """

        def row(window: SpendWindow, start: date) -> SpendEntry:
            """Find a window's row.

            Args:
                window: Day or month.
                start: The window's first day.

            Returns:
                Its totals; zero when it has none.
            """
            key = SpendKey(scope_kind=kind, scope_id=scope_id, window=window, window_start=start)
            return rows.get(key) or SpendEntry.empty(key)

        spent = {
            SpendWindow.DAY: row(SpendWindow.DAY, today),
            SpendWindow.MONTH: row(SpendWindow.MONTH, month),
        }
        budgets = self.spend.budgets
        mine: tuple[BudgetLimit, ...] = ()
        if kind == SPEND_SCOPE_LIBRARY:
            mine = own.get(scope_id.casefold(), ())
            budgets = budgets.for_library(mine)
        return ScopeUsageOut(
            scope=kind,
            id=scope_id,
            day=SpentOut.from_model(spent[SpendWindow.DAY]),
            month=SpentOut.from_model(spent[SpendWindow.MONTH]),
            budgets=[
                BudgetOut.from_model(
                    limit,
                    spent[limit.window],
                    now,
                    next((m for m in mine if m.window is limit.window), None),
                )
                for limit in budgets.limits
                if limit.scope_kind == kind
            ],
        )
