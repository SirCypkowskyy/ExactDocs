from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.errors import ThinkingUnsupportedError
from exactdocs.retrieval.models import (
    InstanceRoles,
    LibraryAi,
    ModelCheck,
    ModelRef,
    ModelRole,
    ProviderProfile,
    RoleBinding,
    ThinkingLevel,
    bind_role,
)
from exactdocs.retrieval.ports.driven import (
    LibraryModes,
    ModelFactory,
    ProviderProfiles,
    RoleThinkingLevels,
    SecretBox,
)
from exactdocs.retrieval.use_cases._providers._no_model_factory import NoModelFactory
from exactdocs.retrieval.use_cases._providers._no_stored_profiles import NoStoredProfiles
from exactdocs.retrieval.use_cases._providers._no_stored_thinking import NoStoredThinking


@dataclass(frozen=True, slots=True, kw_only=True)
class AiProviders:
    """The instance's AI configuration: profiles (configured and stored), roles and overrides.

    Configured profiles (the environment, the TOML file) are read-only and shadow a stored one of
    the same name. Everything is read at each call, so a profile edited over the REST API counts
    at the next one without a restart.
    """

    configured: Sequence[ProviderProfile] = ()
    """The environment's and the file's profiles."""
    stored: ProviderProfiles = field(default_factory=NoStoredProfiles)
    """The profiles managed over the REST API."""
    roles: InstanceRoles = field(default_factory=InstanceRoles)
    """The instance's roles."""
    library_modes: LibraryModes
    """Each library's overrides."""
    factory: ModelFactory = field(default_factory=NoModelFactory)
    """Turns a profile into a callable model."""
    box: SecretBox | None = None
    """Seals keys sent over the REST API; ``None``: they cannot be stored."""
    thinking_levels: RoleThinkingLevels = field(default_factory=NoStoredThinking)
    """The roles' thinking levels set over the REST API (#421); a configured level wins."""

    async def instance_roles(self) -> InstanceRoles:
        """The instance's roles with the thinking levels stored over the REST API.

        A level set in the environment or the configuration file wins over a stored one.

        Returns:
            The roles.
        """
        stored = await self.thinking_levels.levels()
        return replace(
            self.roles,
            llm_thinking=self.roles.llm_thinking or stored.get(ModelRole.LLM),
            judge_thinking=self.roles.judge_thinking or stored.get(ModelRole.JUDGE),
        )

    async def bindings(self) -> list[RoleBinding]:
        """Resolve the instance's roles outside any library, with their thinking levels.

        Returns:
            One binding per role that is set (the judge may default to the LLM).
        """
        roles, defaults = await self.instance_roles(), LibraryAi()
        return [b for r in ModelRole if (b := bind_role(r, roles, defaults)) is not None]

    async def thinking_of(self, role: ModelRole, ai: LibraryAi) -> ThinkingLevel | None:
        """Resolve the thinking level a role's calls send for a library.

        Args:
            role: The role.
            ai: The library's overrides (the defaults outside any library).

        Returns:
            The level, or ``None`` for the provider's default.
        """
        binding = bind_role(role, await self.instance_roles(), ai)
        return None if binding is None else binding.thinking

    async def thinking_problem(self, binding: RoleBinding) -> str | None:
        """Say why a binding's model cannot take its thinking level, when that is known.

        Args:
            binding: The role, its model and its level.

        Returns:
            Why not, or ``None`` when it can, has no level, or that cannot be known.
        """
        if binding.thinking is None:
            return None
        profile = await self.profile(binding.ref.profile)
        if profile is None or self.factory.unsupported(profile) is not None:
            return None
        return await self.factory.thinking_unsupported(profile, binding.ref.model)

    async def refuse_unsupported_thinking(self, roles: InstanceRoles, ai: LibraryAi) -> None:
        """Refuse thinking levels the models they apply to cannot take.

        Args:
            roles: The instance's roles, with only the levels being saved.
            ai: The library's overrides, as they are about to be.

        Raises:
            ThinkingUnsupportedError: A role's model cannot take its level.
        """
        for role in (ModelRole.LLM, ModelRole.JUDGE):
            binding = bind_role(role, roles, ai)
            if binding is None or binding.thinking is None:
                continue
            if (reason := await self.thinking_problem(binding)) is not None:
                raise ThinkingUnsupportedError(role.value, str(binding.ref), reason)

    def configured_profile(self, name: str) -> ProviderProfile | None:
        """Find a configured profile.

        Args:
            name: Its name.

        Returns:
            The profile, or ``None``.
        """
        return next((p for p in self.configured if p.name == name), None)

    async def profile(self, name: str) -> ProviderProfile | None:
        """Find a profile: a configured one first, then a stored one.

        Args:
            name: Its name.

        Returns:
            The profile, or ``None``.
        """
        return self.configured_profile(name) or await self.stored.get(name)

    async def profiles(self) -> list[ProviderProfile]:
        """List every profile: the configured ones, then the stored ones they do not shadow.

        Returns:
            The profiles.
        """
        names = {p.name for p in self.configured}
        stored = [p for p in await self.stored.all() if p.name not in names]
        return [*sorted(self.configured, key=lambda p: p.name), *stored]

    def instance_bindings(self) -> list[RoleBinding]:
        """Resolve the instance's roles, outside any library.

        Returns:
            One binding per role that is set (the judge may default to the LLM).
        """
        defaults = LibraryAi()
        return [b for r in ModelRole if (b := bind_role(r, self.roles, defaults)) is not None]

    def roles_using(self, name: str) -> list[ModelRole]:
        """Name the instance roles set to one of a profile's models.

        Args:
            name: The profile's name.

        Returns:
            The roles.
        """
        return [b.role for b in self.instance_bindings() if b.ref.profile == name]

    async def configured_roles(self, ai: LibraryAi) -> frozenset[ModelRole]:
        """Say which roles resolve to an existing profile under some overrides.

        Args:
            ai: The library's overrides (the defaults outside any library).

        Returns:
            The roles; empty with AI off.
        """
        found: set[ModelRole] = set()
        for role in ModelRole:
            binding = bind_role(role, self.roles, ai)
            if binding is not None and await self.profile(binding.ref.profile) is not None:
                found.add(role)
        return frozenset(found)

    async def resolved(
        self, role: ModelRole, library: str, ai: LibraryAi | None = None
    ) -> tuple[ModelRef, str] | None:
        """Find the model a role uses for a library, and its profile's kind.

        Args:
            role: The role.
            library: The library ID, any letter case.
            ai: The library's overrides, when the caller read them already; ``None`` reads them.

        Returns:
            The model and the kind, or ``None`` when the role does not resolve.
        """
        found = await self.profile_for(role, library, ai)
        return None if found is None else (found[0], found[1].kind.value)

    async def profile_for(
        self, role: ModelRole, library: str, ai: LibraryAi | None = None
    ) -> tuple[ModelRef, ProviderProfile] | None:
        """Find the model a role uses for a library, and its profile as it is now.

        Args:
            role: The role.
            library: The library ID, any letter case.
            ai: The library's overrides, when the caller read them already; ``None`` reads them.

        Returns:
            The model and the profile, or ``None`` when the role does not resolve.
        """
        if ai is None:
            ai = await self.library_modes.ai_of(library)
        binding = bind_role(role, self.roles, ai)
        if binding is None:
            return None
        profile = await self.profile(binding.ref.profile)
        return None if profile is None else (binding.ref, profile)

    async def model_for(self, role: ModelRole, library: str) -> object | None:
        """Build the model a role uses for a library, from the profile as it is now.

        The path every AI pipeline takes (#91 onwards): resolve the role (the library's override,
        else the instance's), read the profile (so an edit over the REST API counts at once), and
        let the factory build it. A library with AI off gets nothing, and nothing is sent.

        Args:
            role: The role.
            library: The library ID, any letter case.

        Returns:
            An opaque handle, or ``None`` when the role does not resolve for the library.
        """
        roles = await self.instance_roles()
        binding = bind_role(role, roles, await self.library_modes.ai_of(library))
        if binding is None:
            return None
        profile = await self.profile(binding.ref.profile)
        if profile is None:
            return None
        match role:
            case ModelRole.EMBEDDING:
                return await self.factory.embedder(profile, binding.ref.model)
            case ModelRole.RERANKER:
                return await self.factory.reranker(profile, binding.ref.model)
            case ModelRole.LLM | ModelRole.JUDGE:
                return await self.factory.chat_model(
                    profile, binding.ref.model, thinking=binding.thinking
                )

    async def check(
        self, binding_role: ModelRole | None, ref: ModelRef, thinking: ThinkingLevel | None = None
    ) -> ModelCheck:
        """Make one minimal call, or say why it cannot be made.

        Args:
            binding_role: The role being checked; ``None`` when not a configured role.
            ref: The profile and model.
            thinking: A chat role's thinking level, as its calls send it.

        Returns:
            The outcome.
        """
        role = binding_role or ModelRole.LLM
        profile = await self.profile(ref.profile)
        if profile is None:
            return ModelCheck(
                role=binding_role,
                profile=ref.profile,
                model=ref.model,
                ok=False,
                error=f"no AI provider {ref.profile!r}",
            )
        if (reason := self.factory.unsupported(profile)) is not None:
            return ModelCheck(
                role=binding_role, profile=ref.profile, model=ref.model, ok=False, error=reason
            )
        return await self.factory.check(profile, ref.model, role, thinking=thinking)
