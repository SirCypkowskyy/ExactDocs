"""The answering agent's port, counted as an answer."""

from dataclasses import dataclass

from exactdocs.bootstrap.serving.usage_meter._meter import Meter
from exactdocs.retrieval.dtos import AnswerQuery, AnswerResult
from exactdocs.retrieval.ports.driven import AnswerProgress
from exactdocs.retrieval.ports.driving import AnswerQuestion
from exactdocs.usage.models import Operation


@dataclass(frozen=True, slots=True, kw_only=True)
class MeteredAnswer:
    """Retrieval's ``AnswerQuestion``, each answer counted (to its library when only one)."""

    answer_question: AnswerQuestion
    """Retrieval's use case."""
    meter: Meter
    """Counts the answer."""

    async def __call__(
        self,
        query: AnswerQuery,
        *,
        caller: str | None = None,
        progress: AnswerProgress | None = None,
    ) -> AnswerResult:
        """Answer, then count it.

        Args:
            query: The question, the libraries and the filters.
            caller: The account asking.
            progress: Hears each tool call.

        Returns:
            The answer.
        """
        result = await self.answer_question(query, caller=caller, progress=progress)
        read = [library.library for library in result.libraries]
        await self.meter.count(Operation.ANSWER, read or query.libraries)
        return result
