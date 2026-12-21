"""Each library's retrieval mode and AI settings, in dicts."""

from dataclasses import dataclass, field

from exactdocs.retrieval.models import BudgetLimit, LibraryAi, RetrievalMode


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryLibraryModes:
    """Implements ``ports.driven.LibraryModes`` in dicts keyed by the case-folded library ID."""

    modes: dict[str, RetrievalMode] = field(default_factory=dict)
    """Mode by case-folded library ID."""
    overrides: dict[str, LibraryAi] = field(default_factory=dict)
    """AI overrides by case-folded library ID."""

    async def mode_of(self, library: str) -> RetrievalMode | None:
        """Read the library's mode.

        Args:
            library: The library ID, any letter case.

        Returns:
            Its mode, or ``None`` when it has none.
        """
        return self.modes.get(library.casefold())

    async def ai_of(self, library: str) -> LibraryAi:
        """Read the library's AI overrides.

        Args:
            library: The library ID, any letter case.

        Returns:
            Its overrides, or the defaults.
        """
        return self.overrides.get(library.casefold(), LibraryAi())

    async def budgets(self) -> dict[str, tuple[BudgetLimit, ...]]:
        """Read the own budgets of every library that has some.

        Returns:
            Each such library's budgets, by case-folded library ID.
        """
        return {key: ai.budgets for key, ai in self.overrides.items() if ai.budgets}

    async def ai_disabled(self) -> frozenset[str]:
        """Read which libraries have AI turned off.

        Returns:
            The case-folded IDs of the libraries whose AI is off.
        """
        return frozenset(key for key, ai in self.overrides.items() if not ai.enabled)

    async def forget(self, library: str) -> None:
        """Drop the library's settings.

        Args:
            library: The library ID, any letter case.
        """
        self.modes.pop(library.casefold(), None)
        self.overrides.pop(library.casefold(), None)

    async def save(self, library: str, mode: RetrievalMode | None, ai: LibraryAi) -> None:
        """Replace the library's settings.

        Args:
            library: The library ID, any letter case.
            mode: The mode; ``None`` removes it.
            ai: The AI overrides; the defaults remove them.
        """
        key = library.casefold()
        if mode is None:
            self.modes.pop(key, None)
        else:
            self.modes[key] = mode
        if ai.is_default:
            self.overrides.pop(key, None)
        else:
            self.overrides[key] = ai

    async def llm_overrides(self) -> frozenset[str]:
        """Name every ``llm`` model a library overrides the instance's with.

        Returns:
            Each ``<profile>:<model>`` once.
        """
        return frozenset(str(ai.llm) for ai in self.overrides.values() if ai.llm is not None)
