"""Provider profiles managed over the REST API: saved, read and listed."""

from typing import Literal, Self

from pydantic import ConfigDict, Field, SecretStr, field_validator

from exactdocs.retrieval.constants._ai import (
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_RETRIES,
    MAX_KEY,
    MAX_URL,
    PROFILE_NAME_PATTERN,
)
from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    AnthropicPlatform,
    AzureAuth,
    KeySource,
    ProfileOrigin,
    ProviderKind,
    ProviderProfile,
)
from exactdocs_kernel import MAX_NAME, MAX_PATH


class ProviderNameQuery(Dto):
    """Which provider profile."""

    name: str = Field(pattern=PROFILE_NAME_PATTERN)
    """The profile's name: lower case, digits, `_` and `-`."""


class SaveProviderCommand(Dto):
    """Create (``create``) or replace a provider profile managed over the REST API."""

    name: str = Field(pattern=PROFILE_NAME_PATTERN)
    """The profile's name, used in roles as `<name>:<model>`: lower case, digits, `_`, `-`."""
    create: bool = False
    """True: fail with `provider_exists` when it exists; false: replace it (or create it)."""
    kind: str = Field(max_length=MAX_NAME)
    """`openai-compatible`, `openai`, `openrouter`, `anthropic`, `azure`, `google-vertex`,
    `google`, `ollama`, `vllm`, `litellm`, `tei`, `system-one` (a decision model behind
    `POST /v1/systemone`, the `judge` role only), `local`, or one of pydantic-ai's OpenAI-API
    providers (`deepseek`, `together`, `fireworks`, `cerebras`, `github`, `vercel`, `moonshotai`,
    `heroku`, `nebius`, `ovhcloud`, `sambanova`, `alibaba`).
    """
    base_url: str | None = Field(default=None, max_length=MAX_URL)
    """The endpoint; required for `openai-compatible`, `ollama`, `vllm`, `litellm`, `tei`,
    `system-one` and `azure`."""
    api_key: SecretStr | None = Field(default=None, max_length=MAX_KEY)
    """The key, sealed with the instance's secret key and never returned. Omitted: keep the stored
    key (see `keep_key`); a profile without a key sends the placeholder `unused`.
    """
    keep_key: bool = True
    """When `api_key` is omitted, keep the key stored before; false removes it."""
    headers: dict[str, str] = Field(default_factory=dict)
    """Extra headers of every call (never returned or logged). No credentials: `Authorization`,
    `Cookie`, `*-key`, `*-token` and the like are refused; the key goes in `api_key`.
    """
    proxy: str | None = Field(default=None, max_length=MAX_URL)
    """An HTTP(S) proxy for this profile only."""
    request_timeout: float = DEFAULT_REQUEST_TIMEOUT
    """Overall timeout of one call, in seconds."""
    max_retries: int = DEFAULT_RETRIES
    """Retries of one call."""
    api_version: str | None = Field(default=None, max_length=MAX_NAME)
    """Azure OpenAI's API version."""
    project: str | None = Field(default=None, max_length=MAX_NAME)
    """Google Cloud project (`google-vertex`, `anthropic` on `vertex`)."""
    location: str | None = Field(default=None, max_length=MAX_NAME)
    """Google Cloud location, or the AWS region of Claude on Bedrock."""
    credentials_file: str | None = Field(default=None, max_length=MAX_PATH)
    """Refused here (422 `invalid_provider`): the server's own cloud identity is configured in
    the environment or the configuration file only.
    """
    credentials: Literal["adc"] | None = None
    """Refused here, as `credentials_file`: configuration only."""
    platform: AnthropicPlatform | None = None
    """`anthropic` only: `api` (default), `vertex`, `foundry` or `bedrock` (needs boto3)."""
    auth: AzureAuth | None = None
    """`key` (the default); `entra` (Entra ID) is refused here: configuration only."""
    resource: str | None = Field(default=None, max_length=MAX_NAME)
    """Azure OpenAI or Claude on Azure AI Foundry: the resource name, instead of `base_url`."""

    @field_validator("base_url", "proxy", "api_version", "project", "location", mode="before")
    @classmethod
    def _blank_text_is_none(cls, value: object) -> object:
        """Treat blank text as unset.

        Args:
            value: The raw field.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class ProviderOut(Dto):
    """A provider profile as the REST API shows it: never its key or its header values."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    name: str
    """Used in roles as `<name>:<model>`."""
    kind: ProviderKind
    """What it talks to."""
    origin: ProfileOrigin
    """`configuration` (the environment or the TOML file: read-only here) or `api`."""
    read_only: bool
    """Changed only where it is configured."""
    base_url: str | None
    """The endpoint; null: the platform's own."""
    key: KeySource
    """Where its key comes from (`none`, `sealed`, `file`, `environment`); never the key."""
    header_names: list[str]
    """The extra headers it sends; their values are never shown."""
    proxy: str | None
    """Its proxy, any password masked."""
    request_timeout: float
    """Overall timeout of one call, in seconds."""
    max_retries: int
    """Retries of one call."""
    api_version: str | None
    """Azure OpenAI's API version."""
    project: str | None
    """Google Cloud project."""
    location: str | None
    """Google Cloud location or AWS region."""
    credentials_file: str | None
    """Google service-account file."""
    credentials: Literal["adc"] | None
    """`adc` when Application Default Credentials are used."""
    platform: AnthropicPlatform | None
    """Where an `anthropic` profile reaches Claude."""
    auth: AzureAuth | None
    """How an Azure profile signs its calls."""
    resource: str | None
    """Azure AI Foundry resource."""
    roles: list[ModelRole]
    """The instance roles set to one of its models."""
    unsupported: str | None
    """Why this installation cannot call it (an extra or an SDK to install); null when it can."""

    @classmethod
    def from_model(
        cls, profile: ProviderProfile, roles: list[ModelRole], unsupported: str | None
    ) -> Self:
        """Describe a profile.

        Args:
            profile: The profile.
            roles: The instance roles that use it.
            unsupported: Why it cannot be called here, if it cannot.

        Returns:
            The description, without secrets.
        """
        return cls(
            name=profile.name,
            kind=profile.kind,
            origin=profile.origin,
            read_only=profile.read_only,
            base_url=profile.base_url,
            key=profile.key,
            header_names=list(profile.header_names),
            proxy=profile.shown_proxy,
            request_timeout=profile.request_timeout,
            max_retries=profile.max_retries,
            api_version=profile.api_version,
            project=profile.project,
            location=profile.location,
            credentials_file=profile.credentials_file,
            credentials="adc" if profile.adc else None,
            platform=profile.platform,
            auth=profile.auth,
            resource=profile.resource,
            roles=roles,
            unsupported=unsupported,
        )


class ProviderListOut(Dto):
    """Every provider profile: the configured ones first, then those stored over the API."""

    providers: list[ProviderOut]
    """The profiles."""
