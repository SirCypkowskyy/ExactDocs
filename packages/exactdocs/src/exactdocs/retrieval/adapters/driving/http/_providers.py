"""The AI provider profiles and the model roles, behind the router of ``/ai``."""

from typing import Annotated, Literal

from fastapi import APIRouter, Path, status
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from exactdocs.retrieval.adapters.driving.http._commands import build_command
from exactdocs.retrieval.adapters.driving.http._spend import embedding_routes, usage_routes
from exactdocs.retrieval.constants import (
    DEFAULT_REQUEST_TIMEOUT,
    DEFAULT_RETRIES,
    MAX_KEY,
    MAX_MODEL_NAME,
    MAX_URL,
    PROFILE_NAME_PATTERN,
)
from exactdocs.retrieval.dtos import (
    CheckProviderCommand,
    ModelChecksOut,
    ProviderListOut,
    ProviderNameQuery,
    ProviderOut,
    RoleListOut,
    RoleOut,
    SaveProviderCommand,
    SetRoleThinkingCommand,
)
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    AnthropicPlatform,
    AzureAuth,
    ThinkingLevel,
)
from exactdocs.retrieval.ports.driving import (
    CheckProvider,
    DeleteProvider,
    EstimateEmbedding,
    GetAiUsage,
    GetEmbeddingProgress,
    GetProvider,
    GetSpendHistory,
    ListProviders,
    ListRoles,
    SaveProvider,
    SetRoleThinking,
)
from exactdocs_kernel import MAX_NAME, MAX_PATH


class ProviderIn(BaseModel):
    """An AI provider profile managed over the REST API. Its key is write-only."""

    model_config = ConfigDict(extra="forbid", use_attribute_docstrings=True)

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
    """Sealed with the instance's secret key and never returned (422 `secret_key_required`
    without one). Omitted: the stored key is kept while the endpoint stays the same.
    """
    keep_key: bool = True
    """When `api_key` is omitted: keep the stored key (false removes it)."""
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
    """`anthropic` only: `api` (default), `vertex`, `foundry` or `bedrock`."""
    auth: AzureAuth | None = None
    """`key` (the default); `entra` (Entra ID) is refused here: configuration only."""
    resource: str | None = Field(default=None, max_length=MAX_NAME)
    """Azure OpenAI or Claude on Azure AI Foundry: the resource name, instead of `base_url`."""


class NewProviderIn(ProviderIn):
    """A new AI provider profile."""

    name: str = Field(pattern=PROFILE_NAME_PATTERN)
    """Used in roles as `<name>:<model>`: lower case, digits, `_` and `-`."""


class RoleThinkingIn(BaseModel):
    """An instance role's thinking level, as the admin sets it."""

    model_config = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    thinking: ThinkingLevel | None = None
    """How much the role's model thinks before it answers: `minimal`, `low`, `medium`, `high` or
    `xhigh`; null: the provider's default. Thinking tokens are billed as output."""


class ProviderCheckIn(BaseModel):
    """What to check: a role and a model, or (empty) the roles that use the profile."""

    model_config = ConfigDict(extra="forbid", use_attribute_docstrings=True)

    role: ModelRole | None = None
    """How to call `model`: `llm`/`judge` (a chat turn), `embedding` or `reranker`."""
    model: str | None = Field(default=None, max_length=MAX_MODEL_NAME)
    """The model to check (needs `role`)."""


def build_ai_router(
    *,
    list_providers: ListProviders,
    get_provider: GetProvider,
    save_provider: SaveProvider,
    delete_provider: DeleteProvider,
    check_provider: CheckProvider,
    list_roles: ListRoles,
    set_role_thinking: SetRoleThinking,
    estimate_embedding: EstimateEmbedding,
    get_embedding_progress: GetEmbeddingProgress,
    get_ai_usage: GetAiUsage,
    get_spend_history: GetSpendHistory,
) -> APIRouter:
    """Build the routes of the AI provider profiles and roles (RET-01..03), admins only.

    Args:
        list_providers: Lists the profiles.
        get_provider: Reads one.
        save_provider: Creates or replaces one.
        delete_provider: Deletes one.
        check_provider: Makes one minimal call per role that uses one.
        list_roles: Shows the instance's roles.
        set_role_thinking: Sets an instance role's thinking level.
        estimate_embedding: Estimates what embedding the versions not embedded yet costs.
        get_embedding_progress: Shows how far each embedding space has got.
        get_ai_usage: Shows spend and budget left per scope.
        get_spend_history: Shows one scope's spend per UTC day or month.

    Returns:
        The router.
    """
    router = APIRouter(prefix="/ai", tags=["ai"])

    @router.get("/providers", name="list_providers")
    async def list_all() -> ProviderListOut:
        """List every AI provider profile: configured ones (read-only), then stored ones.

        Keys and header values are never shown; `key` says where a key comes from.

        Returns:
            The profiles.
        """
        return await list_providers()

    @router.post(
        "/providers",
        name="create_provider",
        status_code=status.HTTP_201_CREATED,
    )
    async def create(body: NewProviderIn) -> ProviderOut:
        """Create an AI provider profile; its key is sealed and never returned.

        Args:
            body: The profile.

        Returns:
            The profile, without its key.
        """
        fields = body.model_dump(exclude={"name"})
        command = build_command(lambda: SaveProviderCommand(name=body.name, create=True, **fields))
        return await save_provider(command)

    @router.get("/providers/{name}", name="get_provider")
    async def get_one(name: Annotated[str, Path(max_length=MAX_NAME)]) -> ProviderOut:
        """Read one AI provider profile.

        Args:
            name: The profile.

        Returns:
            The profile, without its key or header values.
        """
        return await get_provider(build_command(lambda: ProviderNameQuery(name=name)))

    @router.put("/providers/{name}", name="save_provider")
    async def save(
        name: Annotated[str, Path(max_length=MAX_NAME)], body: ProviderIn
    ) -> ProviderOut:
        """Create or replace an AI provider profile; the change counts at the next call.

        A profile from the environment or the configuration file is read-only (409). Without
        `api_key` the stored key is kept, unless the endpoint changed (then send it again).

        Args:
            name: The profile.
            body: Its settings.

        Returns:
            The profile, without its key.
        """
        fields = body.model_dump()
        return await save_provider(build_command(lambda: SaveProviderCommand(name=name, **fields)))

    @router.delete(
        "/providers/{name}", name="delete_provider", status_code=status.HTTP_204_NO_CONTENT
    )
    async def delete(name: Annotated[str, Path(max_length=MAX_NAME)]) -> None:
        """Delete a stored AI provider profile that no instance role uses.

        Args:
            name: The profile.
        """
        await delete_provider(build_command(lambda: ProviderNameQuery(name=name)))

    @router.post("/providers/{name}/check", name="check_provider")
    async def check(
        name: Annotated[str, Path(max_length=MAX_NAME)], body: ProviderCheckIn | None = None
    ) -> ModelChecksOut:
        """Make one minimal call per role that uses the profile (or to the model named).

        Reports each call's latency, the model that answered and an embedding's dimensions.
        A failed call is a check with `status` `error`, not a failed request.

        Args:
            name: The profile.
            body: A role and a model to check instead of the roles that use it.

        Returns:
            One check per call.
        """
        role = None if body is None else body.role
        model = None if body is None else body.model
        command = build_command(lambda: CheckProviderCommand(name=name, role=role, model=model))
        return await check_provider(command)

    @router.get("/roles", name="list_roles")
    async def roles() -> RoleListOut:
        """Show the instance's model roles (set in the environment or the configuration file).

        Returns:
            One entry per role.
        """
        return await list_roles()

    @router.put("/roles/{role}", name="set_role_thinking")
    async def set_thinking(role: ModelRole, body: RoleThinkingIn) -> RoleOut:
        """Set (or clear, with null) the thinking level of the `llm` or `judge` role.

        The level is sent as the provider's own setting at the next call: Google's thinking level
        or budget, Claude's effort or budget, OpenAI's `reasoning_effort`. A level set in the
        environment or the configuration file (`EXACTDOCS_AI__<ROLE>__THINKING`) cannot be
        changed here (409 `role_configured`); another role takes none (422
        `role_takes_no_thinking`); a level the role's model cannot take is refused (422
        `thinking_unsupported`, naming the role and the model).

        Args:
            role: `llm` or `judge`.
            body: The level.

        Returns:
            The role as it is now.
        """
        command = build_command(lambda: SetRoleThinkingCommand(role=role, thinking=body.thinking))
        return await set_role_thinking(command)

    embedding_routes(router, estimate_embedding, get_embedding_progress)

    usage_routes(router, get_ai_usage, get_spend_history)

    return router
