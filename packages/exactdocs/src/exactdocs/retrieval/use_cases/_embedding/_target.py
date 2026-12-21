"""The embedding model the instance is configured with."""

from dataclasses import dataclass

from exactdocs.retrieval.constants._indexes import EMBEDDING_INPUT_FORMAT
from exactdocs.retrieval.models import EmbeddingSpec


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingTarget:
    """The embedding model the instance is configured with now (RET-01).

    Its dimensions are known only when the operator set them: otherwise the model is asked once,
    when its space is created. A space made by this target is ``matches``.
    """

    profile_kind: str
    """The kind of the role's provider profile."""
    model: str
    """The embedding model, as the provider spells it."""
    dimensions: int | None = None
    """The configured dimensions (``EmbeddingSettings(dimensions=...)``), if any."""
    input_format: int = EMBEDDING_INPUT_FORMAT
    """What chunks are embedded from."""

    @property
    def identity(self) -> str:
        """Name the space this target's vectors are compared in, as the agentic cache keys it.

        Returns:
            ``<kind>:<model>:<dimensions or auto>:<input format>``.
        """
        dimensions = "auto" if self.dimensions is None else str(self.dimensions)
        return f"{self.profile_kind}:{self.model}:{dimensions}:{self.input_format}"

    def matches(self, spec: EmbeddingSpec) -> bool:
        """Say whether a space's vectors were made by this target.

        Args:
            spec: The space's spec.

        Returns:
            True when the kind, the model and the input format are this target's, and the
            dimensions too when they are configured.
        """
        same = (spec.profile_kind, spec.model, spec.input_format) == (
            self.profile_kind,
            self.model,
            self.input_format,
        )
        return same and (self.dimensions is None or spec.dimensions == self.dimensions)

    def spec(self, dimensions: int) -> EmbeddingSpec:
        """Describe the space this target's vectors go to.

        Args:
            dimensions: The vectors' size (configured, or what the model answered).

        Returns:
            The spec.
        """
        return EmbeddingSpec(
            profile_kind=self.profile_kind,
            model=self.model,
            dimensions=dimensions,
            input_format=self.input_format,
        )
