"""Set or clear a library's retrieval mode and its AI overrides."""

from dataclasses import dataclass, field

from exactdocs.retrieval.dtos import LibraryRetrievalOut, SetLibraryRetrievalCommand
from exactdocs.retrieval.errors import (
    ProviderUnsupportedError,
    UnknownLibraryError,
    UnknownProviderError,
)
from exactdocs.retrieval.models import Access, LibraryAi, ModelRef
from exactdocs.retrieval.ports.driven import AccessPolicy, AgentAnswerCache, Libraries
from exactdocs.retrieval.use_cases._access import require
from exactdocs.retrieval.use_cases._caches import NoAgentAnswerCache
from exactdocs.retrieval.use_cases._modes._administration._library._retrieval import (
    library_retrieval,
)
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes
from exactdocs.retrieval.use_cases._providers import AiProviders, without_thinking


@dataclass(frozen=True, slots=True, kw_only=True)
class SetLibraryRetrievalUseCase:
    """Implements ``ports.driving.SetLibraryRetrieval``."""

    libraries: Libraries
    """Spells the library ID as the catalog does."""
    modes: RetrievalModes
    """The instance's modes and the libraries' settings."""
    providers: AiProviders
    """The profiles an override may name."""
    answers: AgentAnswerCache = field(default_factory=NoAgentAnswerCache)
    """The agentic answer cache: a library's answers go when its settings are saved."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: SetLibraryRetrievalCommand) -> LibraryRetrievalOut:
        """Validate the settings against what can run with them, then store them.

        A thinking level of the library's own that its model cannot take is refused too
        (``ThinkingUnsupportedError``, from ``AiProviders.refuse_unsupported_thinking``), and so
        is a mode new to the library that the caller's own account may not use
        (``ModeNotAllowedError``, from ``ModeRegistry.check``).

        Args:
            command: The library, its mode and its AI overrides.

        Returns:
            The stored settings, the effective mode and the modes available.

        Raises:
            UnknownLibraryError: There is no such library.
            UnknownProviderError: An override names a profile that does not exist.
            ProviderUnsupportedError: An override names a profile this installation cannot call.
        """
        await require(self.access, command.library, Access.ADMINISTER)
        library = await self.libraries.canonical_id(command.library)
        if library is None:
            raise UnknownLibraryError(command.library)
        ai = LibraryAi(
            enabled=command.ai_enabled,
            llm=self._parse_ref(command.llm),
            judge=self._parse_ref(command.judge),
            reranker=self._parse_ref(command.reranker),
            llm_thinking=command.llm_thinking,
            judge_thinking=command.judge_thinking,
            rerank_top_n=command.rerank_top_n,
            rerank_with=command.rerank_with,
            budgets=command.budgets.limits(),
            repo_guidance=command.repo_guidance,
        )
        if self.modes.spend is not None:
            stored = await self.modes.library_modes.ai_of(library)
            self.modes.spend.budgets.check_library(ai.budgets, stored.budgets)
        for name in sorted(ai.profiles()):
            profile = await self.providers.profile(name)
            if profile is None:
                raise UnknownProviderError(name)
            if (reason := self.providers.factory.unsupported(profile)) is not None:
                raise ProviderUnsupportedError(name, reason)
        # Only the library's own levels are refused here: the instance's were checked when set.
        await self.providers.refuse_unsupported_thinking(without_thinking(self.providers.roles), ai)
        mode = None
        if command.mode is not None:
            mode = (await self.modes.registry(library, ai)).check(command.mode)
            # A mode the caller may not use can stay as it is stored, never be newly set (#731).
            if mode is not await self.modes.library_modes.mode_of(library):
                (await self.modes.for_caller(library, ai)).check(command.mode)
        await self.modes.library_modes.save(library, mode, ai)
        await self.answers.forget_library(library)  # its settings may change what the agent finds
        return await library_retrieval(self.modes, library, mode, ai)

    @staticmethod
    def _parse_ref(text: str | None) -> ModelRef | None:
        """Read an optional ``<profile>:<model>``.

        Args:
            text: The text, or ``None``.

        Returns:
            The reference, or ``None``.
        """
        return None if text is None else ModelRef.parse(text)
