"""One call to each kind of model, to check a profile works, and the errors a call raises."""

import httpx2
from anthropic import AnthropicError
from azure.core.exceptions import AzureError
from google.auth.exceptions import GoogleAuthError
from google.genai.errors import APIError as GoogleAPIError
from openai import OpenAIError
from pydantic_ai import Agent, Embedder
from pydantic_ai.direct import model_request
from pydantic_ai.exceptions import AgentRunError, UserError
from pydantic_ai.messages import ModelRequest
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings

from exactdocs.bootstrap.ai.constants import (
    CHECK_MAX_TOKENS,
    CHECK_PROMPT,
    CHECK_QUESTION,
    CHECK_TEXT,
)
from exactdocs.retrieval.adapters.driven.ai_judge_sdk import decides
from exactdocs.retrieval.errors import RerankerError
from exactdocs.retrieval.ports.driven import Reranker


async def check_chat(model: Model, *, judge: bool = False) -> str:
    """Ask a chat model for one short answer, or a decision model in the judge role one question.

    A decision model writes no text: checked for the ``llm`` role, it fails saying so.

    Args:
        model: The model.
        judge: The check is the ``judge`` role's.

    Returns:
        The model name the provider reported.
    """
    if judge and decides(model):
        asked = await Agent(model, output_type=bool, instructions=CHECK_QUESTION).run(CHECK_TEXT)
        return asked.response.model_name or model.model_name
    response = await model_request(
        model,
        [ModelRequest.user_text_prompt(CHECK_PROMPT)],
        model_settings=ModelSettings(max_tokens=CHECK_MAX_TOKENS),
    )
    return response.model_name or model.model_name


async def check_embedding(embedding: Embedder, text: str) -> tuple[str, int]:
    """Embed one text.

    Args:
        embedding: The embedder.
        text: What to embed.

    Returns:
        The model name the provider reported, and the vector size.
    """
    result = await embedding.embed_query(text)
    return result.model_name, len(result.embeddings[0])


async def check_rerank(reranker: Reranker, model: str, text: str) -> str:
    """Rerank one text against itself.

    Args:
        reranker: The reranker.
        model: The model asked for.
        text: The query and the one candidate.

    Returns:
        The model asked for (the rerank dialects report none).
    """
    await reranker.rerank(text, [text])
    return model


def call_errors() -> tuple[type[Exception], ...]:
    """Name what a failed model call raises, so a check can report it instead of crashing.

    Returns:
        The SDKs' and the transport's error base classes, and the value errors of a bad answer.
    """
    return (
        httpx2.HTTPError,
        OpenAIError,
        AnthropicError,
        GoogleAPIError,
        GoogleAuthError,
        AzureError,
        AgentRunError,
        UserError,
        RerankerError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    )
