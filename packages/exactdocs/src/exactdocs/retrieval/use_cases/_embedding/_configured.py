"""The embedding role as it resolves now: the model, its reference and its profile."""

from dataclasses import dataclass

from exactdocs.retrieval.models import ModelRef, ProviderProfile
from exactdocs.retrieval.use_cases._embedding._target import EmbeddingTarget


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfiguredEmbedding:
    """The embedding role as it resolves now."""

    target: EmbeddingTarget
    """The model and the format its vectors are made with."""
    ref: ModelRef
    """The role's ``<profile>:<model>``."""
    profile: ProviderProfile
    """Its profile, as it is now."""
