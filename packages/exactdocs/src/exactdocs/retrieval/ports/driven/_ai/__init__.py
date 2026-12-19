"""AI model ports of retrieval: provider profiles, the model factory and the models it builds.

- ``_profiles``: provider profiles, sealed keys, roles and thinking levels.
- ``_factory``: the factory that builds a callable model from a profile.
- ``_embedding``: embedding models and their binder.
- ``_reranking``: rerankers.
- ``_llm_steps``: HyDE's hypothetical answer and the candidate judge.
"""

from exactdocs.retrieval.ports.driven._ai._embedding import EmbeddingModels, Embeddings
from exactdocs.retrieval.ports.driven._ai._factory import ModelFactory
from exactdocs.retrieval.ports.driven._ai._llm_steps import CandidateJudge, HypotheticalAnswers
from exactdocs.retrieval.ports.driven._ai._profiles import (
    ModelRoles,
    ProviderProfiles,
    RoleThinkingLevels,
    SecretBox,
)
from exactdocs.retrieval.ports.driven._ai._reranking import Reranker

__all__ = [
    "CandidateJudge",
    "EmbeddingModels",
    "Embeddings",
    "HypotheticalAnswers",
    "ModelFactory",
    "ModelRoles",
    "ProviderProfiles",
    "Reranker",
    "RoleThinkingLevels",
    "SecretBox",
]
