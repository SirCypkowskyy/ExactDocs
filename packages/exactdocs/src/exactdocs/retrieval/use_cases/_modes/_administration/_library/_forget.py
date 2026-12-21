"""Drop what retrieval keeps for a removed library."""

from dataclasses import dataclass, field

from exactdocs.retrieval.dtos import ForgetLibraryCommand
from exactdocs.retrieval.ports.driven import AgentAnswerCache, LibraryModes
from exactdocs.retrieval.use_cases._caches import NoAgentAnswerCache


@dataclass(frozen=True, slots=True, kw_only=True)
class ForgetLibraryUseCase:
    """Implements ``ports.driving.ForgetLibrary``."""

    library_modes: LibraryModes
    """Each library's own mode, dropped with the library."""
    answers: AgentAnswerCache = field(default_factory=NoAgentAnswerCache)
    """The agentic answer cache: the library's answers are dropped too."""

    async def __call__(self, command: ForgetLibraryCommand) -> None:
        """Drop what retrieval keeps per library, so a library re-added later starts clean.

        Args:
            command: The removed library.
        """
        await self.library_modes.forget(command.library)
        await self.answers.forget_library(command.library)
