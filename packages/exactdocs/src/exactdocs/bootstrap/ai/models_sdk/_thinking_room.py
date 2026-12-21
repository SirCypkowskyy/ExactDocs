"""The model wrapper that makes room for thinking in a request's output tokens."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters, StreamedResponse
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings


class ThinkingRoom(WrapperModel):
    """A model whose explicit ``max_tokens`` is raised by its thinking budget.

    The caps ExactDocs sets (HyDE's answer, the judge's ratings, a check) bound the answer; a
    Claude model that thinks within a token budget spends that budget out of the same
    ``max_tokens``, so the budget is added to the cap.
    """

    room: int
    """Output tokens added to an explicit ``max_tokens``."""

    def __init__(self, wrapped: Model, *, room: int) -> None:
        """Wrap a model.

        Args:
            wrapped: The model, built with its thinking settings.
            room: The tokens to add.
        """
        super().__init__(wrapped)
        self.room = room

    def _roomy(self, settings: ModelSettings | None) -> ModelSettings | None:
        """Raise an explicit ``max_tokens`` by the room.

        Args:
            settings: The request's settings.

        Returns:
            The settings with the larger cap, or unchanged without one.
        """
        if settings is None or "max_tokens" not in settings:
            return settings
        return ModelSettings(**{**settings, "max_tokens": settings["max_tokens"] + self.room})

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        """Make a request with the cap raised.

        Args:
            messages: The messages.
            model_settings: The request's settings.
            model_request_parameters: The request's parameters.

        Returns:
            The response.
        """
        return await super().request(
            messages, self._roomy(model_settings), model_request_parameters
        )

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[Any] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        """Stream a request with the cap raised.

        Args:
            messages: The messages.
            model_settings: The request's settings.
            model_request_parameters: The request's parameters.
            run_context: The run's context.

        Yields:
            The streamed response.
        """
        async with super().request_stream(
            messages, self._roomy(model_settings), model_request_parameters, run_context
        ) as stream:
            yield stream
