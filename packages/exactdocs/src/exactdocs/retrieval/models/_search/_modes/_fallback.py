"""Why a search was answered by a cheaper mode than the one it would have used."""

from enum import StrEnum


class FallbackReason(StrEnum):
    """Why a search was answered by a cheaper mode than the one it would have used."""

    MODE_UNAVAILABLE = "mode_unavailable"
    """The account's, the library's or the instance's mode needs a model role that is not
    configured now."""
    MODE_NOT_ALLOWED = "mode_not_allowed"
    """The account's, the library's or the instance's mode is one the account searching may not
    use (an operator's mode rules, #731): the next setting, else the best allowed mode answered."""
    EMBEDDING_IN_PROGRESS = "embedding_in_progress"
    """The version is not embedded with the current model yet."""
    LLM_BUDGET_REACHED = "llm_budget_reached"
    """A spend limit stopped the LLM step."""
    LLM_RATE_LIMITED = "llm_rate_limited"
    """Too many LLM searches in the last minute."""
    VECTOR_STORE_UNAVAILABLE = "vector_store_unavailable"
    """The vector store cannot be loaded here (sqlite-vec), so no hybrid mode can run."""
    EMBEDDING_UNAVAILABLE = "embedding_unavailable"
    """The embedding model failed or timed out on the query: BM25 answered alone."""
    LLM_UNAVAILABLE = "llm_unavailable"
    """The LLM failed or timed out writing HyDE's hypothetical answer: hybrid search answered
    with the query alone."""
    RERANKER_TIMEOUT = "reranker_timeout"
    """The reranker did not answer in time: the candidates keep the order the mode found."""
    RERANKER_FAILED = "reranker_failed"
    """The reranker failed (an error, a bad answer, a profile that cannot rerank): the candidates
    keep the order the mode found."""
    AGENT_LIMIT_REACHED = "agent_limit_reached"
    """The agentic explorer ran past one of its limits (tool calls, model requests, tokens, the
    sandbox's time, memory or host calls, its time): the run ended and a cheaper mode answered."""
    AGENT_FAILED = "agent_failed"
    """The agentic explorer could not finish (the model failed, or kept answering something
    unusable): a cheaper mode answered."""
    AGENT_LOOP_DETECTED = "agent_loop_detected"
    """The agentic explorer made the same call (tool and arguments) as often as a loop takes
    (``max_repeated_calls``, 3 by default): the run ended and a cheaper mode answered."""
