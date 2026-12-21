"""The model roles, their thinking levels and the models the instance sets for them."""

from dataclasses import dataclass
from enum import StrEnum

from exactdocs.retrieval.constants._ai import MAX_MODEL_NAME, PROFILE_NAME
from exactdocs.retrieval.errors import InvalidModelRefError


class ModelRole(StrEnum):
    """A model an operator can configure; which ones are set decides the modes on offer.

    No mode needs ``judge`` to run; the LLM judge (#96) uses it to rerank. It defaults to the
    ``llm`` role.
    """

    EMBEDDING = "embedding"
    """Turns chunks and queries into vectors (hybrid search). Instance-wide only."""
    RERANKER = "reranker"
    """Reorders the best candidates of any mode (reranking is a flag on top of a mode)."""
    LLM = "llm"
    """Writes hypothetical answers (HyDE) and drives the agentic explorer."""
    JUDGE = "judge"
    """An LLM that grades candidates (#96), or a decision model that gives each the probability
    that it answers the query (#735); the ``llm`` role when it is not set."""

    @property
    def thinks(self) -> bool:
        """Say whether the role's model takes a thinking level (#421).

        Returns:
            True for the chat roles, ``llm`` and ``judge``.
        """
        return self in {ModelRole.LLM, ModelRole.JUDGE}


class ThinkingLevel(StrEnum):
    """How much a chat model thinks before it answers (#421); unset: the provider's default.

    Each provider gets its own control for the level: Google's thinking level (Gemini 3 and
    later) or budget (Gemini 2.5), Claude's effort or budget, OpenAI's ``reasoning_effort``.
    Thinking tokens are billed as output, and several providers default to a high level.
    """

    MINIMAL = "minimal"
    """As little as the model allows (models without it get their lowest level)."""
    LOW = "low"
    """Little: enough for HyDE, a judge's ratings and a few tool calls."""
    MEDIUM = "medium"
    """Moderate."""
    HIGH = "high"
    """Much."""
    XHIGH = "xhigh"
    """More than high (models without it get their highest level)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelRef:
    """A role's model: ``<profile>:<model>`` (the model may hold colons, as Ollama's do)."""

    profile: str
    """The provider profile's name."""
    model: str
    """The model (or Azure deployment) name, as the provider spells it."""

    def __post_init__(self) -> None:
        """Check both parts.

        Raises:
            InvalidModelRefError: A part is empty or malformed.
        """
        text = f"{self.profile}:{self.model}"
        if not PROFILE_NAME.fullmatch(self.profile):
            raise InvalidModelRefError(text)
        model = self.model
        if (
            not model
            or len(model) > MAX_MODEL_NAME
            or not model.isprintable()
            or model != model.strip()
        ):
            raise InvalidModelRefError(text)

    @classmethod
    def parse(cls, text: str) -> ModelRef:
        """Read ``<profile>:<model>``.

        Args:
            text: The role as written (the profile part in any letter case).

        Returns:
            The reference.

        Raises:
            InvalidModelRefError: It is not ``<profile>:<model>``.
        """
        profile, colon, model = text.strip().partition(":")
        if not colon:
            raise InvalidModelRefError(text)
        return cls(profile=profile.strip().lower(), model=model.strip())

    def __str__(self) -> str:
        """Write it back as ``<profile>:<model>``.

        Returns:
            The text form.
        """
        return f"{self.profile}:{self.model}"


class RoleSource(StrEnum):
    """Where a role's model came from."""

    INSTANCE = "instance"
    """The instance's setting."""
    LIBRARY = "library"
    """The library's override."""
    LLM = "llm"
    """The judge defaults to the ``llm`` role."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ModelCheck:
    """The outcome of one minimal call to a model (``exactdocs ai check``)."""

    role: ModelRole | None
    """The role checked; ``None`` for a model named by hand."""
    profile: str
    """The profile called."""
    model: str
    """The model asked for."""
    ok: bool
    """The call answered as expected."""
    latency_ms: float = 0.0
    """How long the call took."""
    served_model: str | None = None
    """The model name the provider reported."""
    dimensions: int | None = None
    """An embedding model's vector size."""
    error: str | None = None
    """Why it failed; never holds a key."""


@dataclass(frozen=True, slots=True, kw_only=True)
class InstanceRoles:
    """The roles the operator set for the whole instance (environment or TOML file)."""

    embedding: ModelRef | None = None
    """Embeds chunks and queries; instance-wide only (one vector space per instance)."""
    reranker: ModelRef | None = None
    """Reorders candidates."""
    llm: ModelRef | None = None
    """HyDE and the agentic explorer."""
    judge: ModelRef | None = None
    """The LLM judge; the ``llm`` role when unset."""
    llm_thinking: ThinkingLevel | None = None
    """The ``llm`` role's thinking level; ``None``: the provider's default."""
    judge_thinking: ThinkingLevel | None = None
    """The ``judge`` role's thinking level; ``None``: the ``llm`` role's when the judge is the
    LLM, else the provider's default."""

    def thinking(self, role: ModelRole) -> ThinkingLevel | None:
        """Read the thinking level set for ``role`` itself (no default).

        Args:
            role: The role.

        Returns:
            Its level; always ``None`` for a role that does not think.
        """
        match role:
            case ModelRole.LLM:
                return self.llm_thinking
            case ModelRole.JUDGE:
                return self.judge_thinking
            case _:
                return None

    def explicit(self, role: ModelRole) -> ModelRef | None:
        """Read the model set for ``role`` itself (no default).

        Args:
            role: The role.

        Returns:
            Its model, or ``None``.
        """
        match role:
            case ModelRole.EMBEDDING:
                return self.embedding
            case ModelRole.RERANKER:
                return self.reranker
            case ModelRole.LLM:
                return self.llm
            case ModelRole.JUDGE:
                return self.judge
