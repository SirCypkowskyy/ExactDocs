"""A library's mode, AI overrides and budgets."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import Row, delete, insert, or_, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite._modes._library_rows import (
    budget_columns,
    ref_text,
    stored_budgets,
    stored_guidance,
    stored_ref,
    stored_rerank_with,
)
from exactdocs.retrieval.adapters.driven.sqlite._modes._thinking_rows import (
    stored_thinking,
    thinking_text,
)
from exactdocs.retrieval.adapters.driven.sqlite._tables import library_settings
from exactdocs.retrieval.models import BudgetLimit, LibraryAi, RetrievalMode


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteLibraryModes:
    """Implements ``ports.driven.LibraryModes`` in ``retrieval_library_settings``."""

    engine: AsyncEngine
    """The application database."""

    async def _row(self, library: str) -> Row[Any] | None:
        """Read the library's row.

        Args:
            library: The library ID, any letter case.

        Returns:
            The row, or ``None``.
        """
        async with self.engine.connect() as connection:
            result = await connection.execute(
                select(library_settings).where(library_settings.c.library == library.casefold())
            )
            return result.first()

    async def mode_of(self, library: str) -> RetrievalMode | None:
        """Read the stored mode; a value this build does not know counts as none.

        Args:
            library: The library ID, any letter case.

        Returns:
            Its mode, or ``None``.
        """
        row = await self._row(library)
        stored = None if row is None else row.mode
        return RetrievalMode(stored) if stored in RetrievalMode else None

    async def ai_of(self, library: str) -> LibraryAi:
        """Read the stored overrides; one that no longer parses counts as unset.

        Args:
            library: The library ID, any letter case.

        Returns:
            Its overrides, or the defaults.
        """
        row = await self._row(library)
        if row is None:
            return LibraryAi()
        return LibraryAi(
            enabled=bool(row.ai_enabled),
            llm=stored_ref(row.llm),
            judge=stored_ref(row.judge),
            reranker=stored_ref(row.reranker),
            llm_thinking=stored_thinking(row.llm_thinking),
            judge_thinking=stored_thinking(row.judge_thinking),
            rerank_top_n=row.rerank_top_n,
            rerank_with=stored_rerank_with(row.rerank_with),
            budgets=stored_budgets(row),
            repo_guidance=stored_guidance(row.repo_guidance),
        )

    async def budgets(self) -> dict[str, tuple[BudgetLimit, ...]]:
        """Read the own budgets of every library that has some, in one query.

        Returns:
            Each such library's budgets, by case-folded library ID.
        """
        columns = library_settings.c
        query = select(library_settings).where(
            or_(
                columns.daily_usd_micros.is_not(None),
                columns.monthly_usd_micros.is_not(None),
                columns.daily_tokens.is_not(None),
                columns.monthly_tokens.is_not(None),
            )
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return {row.library: stored_budgets(row) for row in rows}

    async def ai_disabled(self) -> frozenset[str]:
        """Read which libraries have AI turned off, in one query.

        Returns:
            The case-folded IDs of the libraries whose AI is off.
        """
        query = select(library_settings.c.library).where(library_settings.c.ai_enabled == 0)
        async with self.engine.connect() as connection:
            return frozenset((await connection.execute(query)).scalars())

    async def forget(self, library: str) -> None:
        """Delete the library's row.

        Args:
            library: The library ID, any letter case.
        """
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(
                delete(library_settings).where(library_settings.c.library == library.casefold())
            )

    async def save(self, library: str, mode: RetrievalMode | None, ai: LibraryAi) -> None:
        """Replace the library's row; the defaults delete it.

        Args:
            library: The library ID, any letter case.
            mode: The mode, or ``None``.
            ai: The AI overrides.
        """
        key = library.casefold()
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            await connection.execute(
                delete(library_settings).where(library_settings.c.library == key)
            )
            if mode is not None or not ai.is_default:
                await connection.execute(
                    insert(library_settings).values(
                        library=key,
                        mode=None if mode is None else mode.value,
                        ai_enabled=int(ai.enabled),
                        llm=ref_text(ai.llm),
                        judge=ref_text(ai.judge),
                        reranker=ref_text(ai.reranker),
                        llm_thinking=thinking_text(ai.llm_thinking),
                        judge_thinking=thinking_text(ai.judge_thinking),
                        rerank_top_n=ai.rerank_top_n,
                        rerank_with=None if ai.rerank_with is None else ai.rerank_with.value,
                        repo_guidance=ai.repo_guidance.value,
                        **budget_columns(ai),
                    )
                )

    async def llm_overrides(self) -> frozenset[str]:
        """Name every ``llm`` model a library overrides the instance's with.

        Returns:
            Each ``<profile>:<model>`` once.
        """
        statement = (
            select(library_settings.c.llm).where(library_settings.c.llm.is_not(None)).distinct()
        )
        async with self.engine.connect() as connection:
            texts = (await connection.execute(statement)).scalars().all()
        return frozenset(str(ref) for text in texts if (ref := stored_ref(text)) is not None)
