"""What a provider profile talks to, how it signs its calls and who manages it."""

from enum import StrEnum

from exactdocs.retrieval.constants._ai import _EXCLUDED_KINDS, _HOSTED_KINDS, _SELF_HOSTED_KINDS
from exactdocs.retrieval.errors import InvalidProviderError


class ProviderKind(StrEnum):
    """What a provider profile talks to; each maps to one pydantic-ai provider and model class.

    See the table in docs/decisions/ai-retrieval/providers.md (*Provider abstraction*). Kinds whose
    SDK is not in ``exactdocs[ai]`` (Bedrock, Groq, Mistral, Cohere, xAI, Hugging Face) are reached
    as ``openai-compatible`` or through ``litellm``.
    """

    OPENAI_COMPATIBLE = "openai-compatible"
    """Any gateway speaking the OpenAI Chat Completions API: a base URL, an optional key."""
    OPENAI = "openai"
    OPENROUTER = "openrouter"
    ANTHROPIC = "anthropic"
    """Claude: the Anthropic API, or Claude on Vertex AI, Azure AI Foundry or Bedrock."""
    AZURE = "azure"
    """Azure OpenAI, with a key or Entra ID; the model name is the deployment."""
    GOOGLE_VERTEX = "google-vertex"
    GOOGLE = "google"
    """The Gemini API."""
    OLLAMA = "ollama"
    VLLM = "vllm"
    LITELLM = "litellm"
    DEEPSEEK = "deepseek"
    TOGETHER = "together"
    FIREWORKS = "fireworks"
    CEREBRAS = "cerebras"
    GITHUB = "github"
    """GitHub Models."""
    VERCEL = "vercel"
    MOONSHOTAI = "moonshotai"
    HEROKU = "heroku"
    NEBIUS = "nebius"
    OVHCLOUD = "ovhcloud"
    SAMBANOVA = "sambanova"
    ALIBABA = "alibaba"
    TEI = "tei"
    """Hugging Face Text Embeddings Inference serving a reranker (``POST /rerank``): the
    ``reranker`` role only."""
    SYSTEM_ONE = "system-one"
    """A decision model behind the System One API (``POST <base_url>/v1/systemone``, #735):
    TypeSafe's Jev, the decision models Ollama runs, basal. It answers typed questions with
    probabilities and writes no text: the ``judge`` role only."""
    LOCAL = "local"
    """Models in this process (fastembed, the ``[local]`` extra, #245): no endpoint at all."""

    @classmethod
    def parse(cls, name: str, text: str) -> ProviderKind:
        """Read a kind as written in a profile.

        Args:
            name: The profile, for the error message.
            text: The kind, any letter case.

        Returns:
            The kind.

        Raises:
            InvalidProviderError: The kind is unknown, or its SDK is not included.
        """
        wanted = text.strip().lower()
        try:
            return cls(wanted)
        except ValueError:
            pass
        if wanted in _EXCLUDED_KINDS:
            reason = (
                f"kind {wanted!r} needs an SDK that exactdocs[ai] does not include; reach it "
                "through its OpenAI-compatible endpoint (kind openai-compatible) or LiteLLM"
            )
        else:
            reason = f"unknown kind; one of {', '.join(k.value for k in cls)}"
        raise InvalidProviderError(name, reason)

    @property
    def needs_base_url(self) -> bool:
        """Say whether the kind has no endpoint of its own (a gateway, a server, Azure).

        Returns:
            True when a profile of this kind must give ``base_url``.
        """
        return self.value in _SELF_HOSTED_KINDS

    @property
    def needs_key(self) -> bool:
        """Say whether every call of the kind needs a key (a hosted platform).

        Returns:
            True when a profile of this kind must have a key.
        """
        return self.value in _HOSTED_KINDS

    @property
    def has_embeddings(self) -> bool:
        """Say whether the kind can serve the embedding role.

        Returns:
            False for Anthropic (no embedding API), TEI (served here as a reranker) and the
            System One API (decision models).
        """
        return self not in {ProviderKind.ANTHROPIC, ProviderKind.TEI, ProviderKind.SYSTEM_ONE}

    @property
    def has_chat(self) -> bool:
        """Say whether the kind can serve the ``llm`` and ``judge`` roles.

        Returns:
            False for TEI, which serves a reranker only. True for the System One API, whose
            decision models serve the ``judge`` role and no other: they write no text, so every
            call of the ``llm`` role fails on one.
        """
        return self is not ProviderKind.TEI


class AnthropicPlatform(StrEnum):
    """Where an ``anthropic`` profile reaches Claude."""

    API = "api"
    """The Anthropic API (or a gateway at ``base_url``)."""
    VERTEX = "vertex"
    """Claude on Google Vertex AI: ``project``, ``location`` and Google credentials."""
    FOUNDRY = "foundry"
    """Claude on Azure AI Foundry: ``base_url`` or ``resource``, a key or Entra ID."""
    BEDROCK = "bedrock"
    """Claude on Amazon Bedrock: ``location`` is the AWS region; needs boto3 (not in images)."""


class AzureAuth(StrEnum):
    """How an Azure profile (Azure OpenAI, Claude on Foundry) signs its calls."""

    KEY = "key"
    """The profile's key."""
    ENTRA = "entra"
    """Entra ID: managed identity, workload identity or a client secret from the environment."""


class KeySource(StrEnum):
    """Where a profile's key comes from. The key itself never enters retrieval's models."""

    NONE = "none"
    """No key: the placeholder ``unused`` is sent, never an SDK's environment variable."""
    SEALED = "sealed"
    """Stored over the REST API, sealed by the secret box."""
    FILE = "file"
    """``api_key_file``: read at every call, so a rotated Docker or Kubernetes secret counts."""
    ENVIRONMENT = "environment"
    """``EXACTDOCS_AI__PROVIDERS__<NAME>__API_KEY``, held by bootstrap only."""


class ProfileOrigin(StrEnum):
    """Who manages a profile."""

    CONFIGURATION = "configuration"
    """The environment or the TOML file: read-only over the REST API."""
    API = "api"
    """The REST API (and the UI, #102): stored by retrieval."""
