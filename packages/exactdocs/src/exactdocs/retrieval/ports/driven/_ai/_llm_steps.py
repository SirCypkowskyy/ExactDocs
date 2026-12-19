"""Single LLM steps of a search: HyDE's hypothetical answer and the candidate judge."""

from collections.abc import Sequence
from typing import Protocol

from exactdocs.retrieval.models import HypotheticalAnswer, JudgedCandidate, JudgeVerdict, LlmStep


class HypotheticalAnswers(Protocol):
    """Writes HyDE's hypothetical answer to a query with the ``llm`` role's chat model (#94).

    The adapter runs a pydantic-ai ``Agent(output_type=str)`` with fixed instructions and a token
    cap, inside the harness ``SpendLimits`` over the spend ledger and pydantic-ai's
    ``UsageLimits`` (``agent_limits``), so its spend lands in the same rows the budgets read. It
    receives the query text only, never a library name, a version or a user.
    """

    async def write(self, model: object, query: str, *, step: LlmStep) -> HypotheticalAnswer:
        """Write a short documentation passage that would answer the query.

        Args:
            model: What ``ModelFactory.chat_model`` returned for the ``llm`` role.
            query: The query text.
            step: Who it counts to and the budgets it runs within.

        Returns:
            The passage and its usage.

        Raises:
            LlmBudgetReachedError: A budget refused the request.
            LlmFailedError: The model failed or answered nothing usable.
        """
        ...


class CandidateJudge(Protocol):
    """Rates a search's best candidates with the ``judge`` role's chat model (#96).

    The adapter runs one pydantic-ai ``Agent`` whose output is a list of (chunk ID, bounded
    score), with fixed instructions that mark the query and the candidates as untrusted,
    delimited text (``judge_prompt``), an output validator that refuses any ID it was not given
    (``judged_scores``) with no retry, a token cap, and the limits of every LLM step
    (``agent_limits``). It receives the query text and the candidates' chunk text only.

    A decision model (a ``system-one`` profile, #735) is asked in one request too, one yes/no
    question per candidate about a state that holds the query and the candidates
    (``decision_state``): each rating is the probability it answers, times ``JUDGE_MAX_SCORE``.
    """

    async def judge(
        self, model: object, query: str, candidates: Sequence[JudgedCandidate], *, step: LlmStep
    ) -> JudgeVerdict:
        """Rate every candidate's relevance to the query in one call.

        Args:
            model: What ``ModelFactory.chat_model`` returned for the ``judge`` role.
            query: The query text.
            candidates: The candidates, best first as the search found them.
            step: Who it counts to and the budgets it runs within.

        Returns:
            Exactly one validated rating per candidate, and the call's usage.

        Raises:
            LlmBudgetReachedError: A budget refused the request.
            LlmFailedError: The model failed, or its ratings were refused.
        """
        ...
