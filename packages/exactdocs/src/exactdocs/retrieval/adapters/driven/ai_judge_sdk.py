"""The pydantic-ai side of ``ai_judge``: loaded only once a judge rates candidates.

One ``Agent(output_type=list[Rating])`` per search: every candidate rated in a single call,
each rating a positional ID (``c1`` ...) and a whole score from 0 to ``JUDGE_MAX_SCORE``
(bounded by the schema). The prompt delimits the query and the candidates as untrusted text
(``judge_prompt``) and the instructions say so. An output validator refuses ratings that are not
exactly one per candidate given (``judged_scores``), with no retry (``retries=0``): a judge that
names an ID it was not given, which a candidate's text may have asked for, is refused at once and
the search keeps its order. The run is inside the limits of every LLM step (``agent_limits``)
and an output token cap that grows with the candidates (``judge_max_tokens``). The model comes
instrumented from the factory, without content.

A decision model (#735: pydantic-ai's ``DecisionModel``, here the System One API's) writes no
text and fills no list, so it is asked another way, still in one request: the state is the query
and the candidates by position (``decision_state``, sent as JSON), and the output type has one
field per candidate, a number from 0 to 1 whose question is ``DECISION_QUESTION``. pydantic-ai
sends each field as a yes/no question and the field gets the probability of yes; it refuses an
answer that is not exactly one probability per question. The same limits and spend apply.
"""

from collections.abc import Sequence
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, create_model
from pydantic_ai import Agent, ModelRetry, StructuredContent
from pydantic_ai.models import Model
from pydantic_ai.models.decision import DecisionModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.run import AgentRunResult
from pydantic_ai.settings import ModelSettings
from pydantic_ai_harness.spend_limits import SpendLimitExceeded

from exactdocs.retrieval.adapters.driven.harness_spend import AgentLimits, agent_limits
from exactdocs.retrieval.constants import DECISION_QUESTION, JUDGE_INSTRUCTIONS, JUDGE_MAX_SCORE
from exactdocs.retrieval.errors import InvalidJudgmentError, LlmBudgetReachedError, LlmFailedError
from exactdocs.retrieval.models import (
    JudgedCandidate,
    JudgeRating,
    JudgeVerdict,
    LlmStep,
    decision_state,
    judge_id,
    judge_max_tokens,
    judge_prompt,
    judged_scores,
)
from exactdocs.retrieval.ports.driven import SpendLedger


class Rating(BaseModel):
    """One candidate's rating, as the judge must answer it."""

    model_config = ConfigDict(extra="forbid", strict=True, use_attribute_docstrings=True)

    id: str
    """The candidate's id, exactly as given (``c1``, ``c2``...)."""
    score: int = Field(ge=0, le=JUDGE_MAX_SCORE)
    """0 (unrelated) to 10 (directly answers the query)."""


def _ratings(output: Sequence[Rating]) -> tuple[JudgeRating, ...]:
    """Turn the agent's output into the domain's ratings.

    Args:
        output: The validated output.

    Returns:
        The ratings, in the judge's order.
    """
    return tuple(JudgeRating(id=r.id, score=r.score) for r in output)


async def judge(
    handle: object,
    query: str,
    candidates: Sequence[JudgedCandidate],
    *,
    step: LlmStep,
    ledger: SpendLedger,
) -> JudgeVerdict:
    """Run the judge's agent on the query and the candidates.

    A budget that is used up ends the run with ``LlmBudgetReachedError``, and a run that fails
    or whose ratings are refused with ``LlmFailedError`` (``_run``): only the error's type (or
    the validator's fixed fault) is kept, never its message, which may echo the prompt.

    Args:
        handle: What ``ModelFactory.chat_model`` returned: a pydantic-ai ``Model``.
        query: The query text.
        candidates: The candidates, best first.
        step: Who it counts to and the budgets it runs within.
        ledger: The spend ledger.

    Returns:
        One validated rating per candidate and the tokens the provider reported.

    Raises:
        LlmFailedError: The handle is no chat model.
    """
    name = getattr(handle, "model_name", "unknown")
    if not isinstance(handle, Model):
        raise LlmFailedError(str(name), "not a chat model")
    limits = agent_limits(
        ledger=ledger,
        budgets=step.budgets,
        caller=step.caller,
        clock=step.clock,
        price=step.price,
    )
    if decides(handle):
        return await _decide(handle, query, candidates, limits)
    agent = Agent(
        handle,
        output_type=list[Rating],
        instructions=JUDGE_INSTRUCTIONS,
        model_settings=ModelSettings(max_tokens=judge_max_tokens(len(candidates))),
        retries=0,
        capabilities=[limits.spend],
    )
    refused: list[InvalidJudgmentError] = []

    @agent.output_validator
    def _only_given(output: list[Rating]) -> list[Rating]:
        """Refuse ratings that are not exactly one per candidate given.

        Args:
            output: The ratings as the model answered them, each already bounded.

        Returns:
            The same ratings.

        Raises:
            ModelRetry: They name an ID not given, rate one twice or miss one; with no retry
                left, the run fails.
        """
        try:
            judged_scores(candidates, _ratings(output))
        except InvalidJudgmentError as error:
            refused.append(error)
            raise ModelRetry(error.fault) from error  # retries=0: refused, never asked again
        return output

    result = await _run(agent, judge_prompt(query, candidates), limits, refused)
    usage = result.usage
    return JudgeVerdict(
        ratings=_ratings(result.output),
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
    )


async def _run[T](
    agent: Agent[None, T],
    prompt: str | Sequence[StructuredContent],
    limits: AgentLimits,
    refused: Sequence[InvalidJudgmentError] = (),
) -> AgentRunResult[T]:
    """Run a judge's agent once within the step's limits.

    Args:
        agent: The agent.
        prompt: What it judges.
        limits: The step's usage limits.
        refused: What the output validator refused, if it did.

    Returns:
        The run's result.

    Raises:
        LlmBudgetReachedError: ``SpendLimits`` refused the request (a budget is used up).
        LlmFailedError: The run failed; only the error's type (or the validator's fixed fault)
            is kept.
    """
    name = getattr(agent.model, "model_name", "unknown")
    try:
        return await agent.run(prompt, usage_limits=limits.usage)
    except SpendLimitExceeded as error:
        raise LlmBudgetReachedError(name) from error
    except Exception as error:  # the provider's, the transport's, the validator's, pydantic-ai's
        reason = refused[-1].fault if refused else type(error).__name__
        raise LlmFailedError(name, reason) from error


def decides(handle: object) -> bool:
    """Say whether a model is a decision model, behind any wrapper (the instrumentation's).

    Args:
        handle: A pydantic-ai model.

    Returns:
        True for a model that answers typed questions and writes no text.
    """
    while isinstance(handle, WrapperModel):
        handle = handle.wrapped
    return isinstance(handle, DecisionModel)


async def _decide(
    handle: Model, query: str, candidates: Sequence[JudgedCandidate], limits: AgentLimits
) -> JudgeVerdict:
    """Ask a decision model, in one request, how likely each candidate answers the query.

    Args:
        handle: The decision model.
        query: The query text.
        candidates: The candidates, best first.
        limits: The step's spend and usage limits.

    Returns:
        One rating per candidate (its probability times ``JUDGE_MAX_SCORE``) and the tokens the
        API reported.
    """
    ids = [judge_id(i) for i in range(len(candidates))]
    fields: dict[str, Any] = {
        i: (Annotated[float, Field(ge=0, le=1, description=DECISION_QUESTION.format(id=i))], ...)
        for i in ids
    }
    relevance = create_model("Relevance", __config__=ConfigDict(extra="forbid"), **fields)
    agent = Agent(handle, output_type=relevance, retries=0, capabilities=[limits.spend])
    result = await _run(agent, [StructuredContent(decision_state(query, candidates))], limits)
    usage = result.usage
    return JudgeVerdict(
        ratings=tuple(
            JudgeRating(id=i, score=getattr(result.output, i) * JUDGE_MAX_SCORE) for i in ids
        ),
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
    )
