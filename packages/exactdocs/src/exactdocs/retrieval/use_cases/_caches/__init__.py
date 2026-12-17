"""Stand-ins for the HyDE and agentic answer caches when a build keeps neither."""

from exactdocs.retrieval.use_cases._caches._no_agent_answers import NoAgentAnswerCache
from exactdocs.retrieval.use_cases._caches._no_hypotheses import NoHypothesisCache

__all__ = ["NoAgentAnswerCache", "NoHypothesisCache"]
