"""Keep the validated roles with the local runtime that checked their models."""

from dataclasses import dataclass

from exactdocs.bootstrap.ai.local import LocalModels
from exactdocs.bootstrap.ai.models import AiModels, ConfiguredAi, PydanticAiModels
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.ports.driven import ModelFactory, SecretBox


@dataclass(frozen=True, slots=True, kw_only=True)
class AiRuntime:
    """The local runtime and the configuration that survived startup checks."""

    local: LocalModels
    """Loads local models at warm-up and on demand."""
    configured: ConfiguredAi
    """Validated profiles and roles, with missing local models disabled."""

    def model_factory(self, settings: Settings, box: SecretBox | None) -> ModelFactory:
        """Use the same local runtime for validation, warm-up and model calls.

        Args:
            settings: Proxy settings for remote providers.
            box: Opens stored profiles' keys.

        Returns:
            The factory for local and remote profiles.
        """
        return AiModels(
            remote=PydanticAiModels(
                keys=self.configured.keys,
                box=box,
                network=outbound_network(settings.outbound),
                use_instance_proxy=settings.ai.use_instance_proxy,
            ),
            local=self.local,
        )
