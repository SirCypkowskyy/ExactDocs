"""How a search runs: the retrieval modes chosen for it and the pipeline of each mode.

Each library's mode and AI overrides, the stored mode rules, who is searching, and the
pipeline a mode runs.
"""

from collections.abc import Mapping, Sequence
from typing import Protocol

from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs.retrieval.models import (
    BudgetLimit,
    LibraryAi,
    ModeRule,
    PipelineAnswer,
    PipelineRequest,
    RetrievalMode,
    Searcher,
)


class LibraryModes(Protocol):
    """Each library's own retrieval settings: its mode and its AI overrides (RET-06).

    Library IDs match in any letter case.
    """

    async def mode_of(self, library: str) -> RetrievalMode | None:
        """Read the library's mode.

        Args:
            library: The library ID, any letter case.

        Returns:
            The mode, or ``None`` when it has none (the instance's applies).
        """
        ...

    async def ai_of(self, library: str) -> LibraryAi:
        """Read the library's AI overrides.

        Args:
            library: The library ID, any letter case.

        Returns:
            Its overrides; the defaults (AI on, nothing overridden) when it has none.
        """
        ...

    async def budgets(self) -> Mapping[str, tuple[BudgetLimit, ...]]:
        """Read the own budgets of every library that has some, in one read.

        Returns:
            Each such library's budgets, by case-folded library ID.
        """
        ...

    async def ai_disabled(self) -> frozenset[str]:
        """Read which libraries have AI turned off, in one read.

        Returns:
            The case-folded IDs of the libraries whose AI is off.
        """
        ...

    async def forget(self, library: str) -> None:
        """Drop everything stored for a library that was removed (a no-op when nothing is).

        Args:
            library: The library ID, any letter case.
        """
        ...

    async def save(self, library: str, mode: RetrievalMode | None, ai: LibraryAi) -> None:
        """Store the library's settings, replacing what it had.

        Args:
            library: The library ID as the catalog spells it.
            mode: The mode; ``None`` for the instance's.
            ai: The AI overrides; the defaults with no mode remove the library's row.
        """
        ...

    async def llm_overrides(self) -> frozenset[str]:
        """Name every ``llm`` model a library overrides the instance's with.

        Returns:
            Each ``<profile>:<model>`` once.
        """
        ...


class RetrievalPipeline(Protocol):
    """One way of finding the chunks of one version that answer a query (a retrieval mode).

    The use cases pick the mode (call, then library, then instance, then the best available, see
    ``ModeRegistry``) and run the pipeline registered for it. Version is a hard filter: every
    hit must come from ``request.version``. A pipeline that cannot do its part (a version not
    embedded yet, a budget reached) answers with a cheaper mode and says why in the answer; it
    raises only for what would fail any mode.
    """

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        """Search the version.

        Args:
            request: The version, the query, the tag filter, the limit and the rerank flag.

        Returns:
            At most ``request.limit`` hits, best first, with the mode that really answered.
        """
        ...


class Searchers(Protocol):
    """Who is searching, for the mode rules (#731): a bridge to identity's accounts and groups."""

    async def current(self) -> Searcher | None:
        """Describe the account of the current request.

        Returns:
            Its account role and its groups; ``None`` when no person made the request (the
            command line, a stdio MCP process, a job), which no mode rule limits.
        """
        ...


class ModeSettings(Protocol):
    """The mode rules operators stored and each account's own default mode (#731)."""

    async def rules(self) -> Sequence[ModeRule]:
        """Read every stored mode rule.

        Returns:
            The rules, roles before groups, each kind sorted by subject; a mode this build does
            not know is left out of its rule.
        """
        ...

    async def save_rule(self, rule: ModeRule) -> None:
        """Store a rule, replacing the one its role or group had.

        Args:
            rule: The rule.
        """
        ...

    async def remove_rule(self, kind: ModeRuleKind, subject: str) -> bool:
        """Delete the rule of a role or a group.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group.

        Returns:
            Whether there was one.
        """
        ...

    async def account_mode(self, account: str) -> RetrievalMode | None:
        """Read the default mode an account chose for its own searches.

        Args:
            account: The account's ID.

        Returns:
            The mode, or ``None`` when it chose none.
        """
        ...

    async def set_account_mode(self, account: str, mode: RetrievalMode | None) -> None:
        """Store an account's own default mode, or clear it.

        Args:
            account: The account's ID.
            mode: The mode, or ``None``.
        """
        ...
