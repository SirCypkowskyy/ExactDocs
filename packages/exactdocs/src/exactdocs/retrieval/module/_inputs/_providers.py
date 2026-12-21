"""The AI providers retrieval calls: profiles, roles, the model factory and embeddings."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.constants._modes import QUERY_EMBEDDING_TIMEOUT
from exactdocs.retrieval.constants._spending import DEFAULT_EMBEDDING_BATCH
from exactdocs.retrieval.models import InstanceRoles, ProviderProfile
from exactdocs.retrieval.ports.driven import (
    EmbeddingModels,
    ModelFactory,
    ModelRoles,
    ProviderProfiles,
    RoleThinkingLevels,
    SecretBox,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelProviders:
    """Where retrieval's models come from, and how it embeds with them. Nothing by default."""

    roles: ModelRoles | None = None
    """Replaces the role resolution over the profiles and roles below (tests)."""
    configured_profiles: Sequence[ProviderProfile] = ()
    """The provider profiles of the environment and the configuration file, read-only."""
    stored_profiles: ProviderProfiles | None = None
    """The provider profiles stored over the REST API; none without it."""
    thinking_levels: RoleThinkingLevels | None = None
    """The roles' thinking levels stored over the REST API; none without it."""
    instance_roles: InstanceRoles | None = None
    """The instance's model roles."""
    models: ModelFactory | None = None
    """Builds callable models; nothing can be called without it."""
    secret_box: SecretBox | None = None
    """Seals keys sent over the REST API; they are refused without it."""
    embedding_models: EmbeddingModels | None = None
    """Wraps the embedder the factory builds; nothing is embedded without it."""
    embedding_dimensions: int | None = None
    """The embedding role's vector size, if it sets one."""
    embedding_batch_size: int = DEFAULT_EMBEDDING_BATCH
    """How many chunks one embedding call sends."""
    query_embedding_timeout: float = QUERY_EMBEDDING_TIMEOUT
    """Seconds ``hybrid`` waits for a query's embedding."""
