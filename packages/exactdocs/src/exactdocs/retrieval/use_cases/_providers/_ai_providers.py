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
    ThinkingLevel,
)
from exactdocs.retrieval.ports.driven import (
    LibraryModes,
    ModelFactory,
    ProviderProfiles,
    RoleThinkingLevels,
    SecretBox,
)
from exactdocs.retrieval.use_cases._providers._bindings import RoleBindings
from exactdocs.retrieval.use_cases._providers._model_check import check_model
from exactdocs.retrieval.use_cases._providers._no_model_factory import NoModelFactory
from exactdocs.retrieval.use_cases._providers._no_stored_profiles import NoStoredProfiles
from exactdocs.retrieval.use_cases._providers._no_stored_thinking import NoStoredThinking
from exactdocs.retrieval.use_cases._rules._policy import RoleBinding


@dataclass(frozen=True, slots=True, kw_only=True)
class AiProviders:
    """The instance's AI configuration: profiles (configured and stored), roles and overrides.

    Configured profiles (the environment, the TOML file) are read-only and shadow a stored one of
    the same name. Everything is read at each call, so a profile edited over the REST API counts
    at the next one without a restart.
    """

    configured_profiles: Sequence[ProviderProfile] = ()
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

    def without_stored_thinking(self, ai: LibraryAi) -> RoleBindings:
        """Resolve availability and model names without querying the thinking store.

        Args:
            ai: Library overrides or empty defaults for the instance.

        Returns:
            Bindings from configuration and library overrides alone.
        """
        return RoleBindings(roles=self.roles, ai=ai)

    async def with_stored_thinking(
        self, library: str | None, ai: LibraryAi | None = None
    ) -> RoleBindings:
        """Include stored levels for model calls and role settings. Configuration wins.

        Args:
            library: Library ID or ``None`` for the instance.
            ai: Overrides already read by the caller.

        Returns:
            Bindings with the effective thinking levels.
        """
        stored = await self.thinking_levels.levels()
        roles = replace(
            self.roles,
            llm_thinking=self.roles.llm_thinking or stored.get(ModelRole.LLM),
            judge_thinking=self.roles.judge_thinking or stored.get(ModelRole.JUDGE),
        )
        return RoleBindings(roles=roles, ai=await self._overrides(library, ai))

    async def bindings(self) -> list[RoleBinding]:
        """Resolve the instance's roles outside any library, with their thinking levels.

        Returns:
            One binding per role that is set (the judge may default to the LLM).
        """
        return (await self.with_stored_thinking(None)).all()

    async def thinking_of(self, role: ModelRole, ai: LibraryAi) -> ThinkingLevel | None:
        """Resolve the thinking level a role's calls send for a library.

        Args:
            role: The role.
            ai: The library's overrides (the defaults outside any library).

        Returns:
            The level, or ``None`` for the provider's default.
        """
        binding = (await self.with_stored_thinking(None, ai)).get(role)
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
        proposed = RoleBindings(roles=roles, ai=ai)
        for role in (ModelRole.LLM, ModelRole.JUDGE):
            binding = proposed.get(role)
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
        return next((p for p in self.configured_profiles if p.name == name), None)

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
        names = {p.name for p in self.configured_profiles}
        stored = [p for p in await self.stored.all() if p.name not in names]
        return [*sorted(self.configured_profiles, key=lambda p: p.name), *stored]

    def roles_using(self, name: str) -> list[ModelRole]:
        """Name the instance roles set to one of a profile's models.

        Args:
            name: The profile's name.

        Returns:
            The roles.
        """
        bindings = self.without_stored_thinking(LibraryAi())
        return [b.role for b in bindings.all() if b.ref.profile == name]

    async def _overrides(self, library: str | None, ai: LibraryAi | None) -> LibraryAi:
        """Use the caller's snapshot, or load the library's overrides once.

        Args:
            library: Library ID or ``None`` for instance scope.
            ai: Overrides already read or proposed by the caller.

        Returns:
            The applicable overrides, empty outside a library.
        """
        if ai is not None:
            return ai
        return LibraryAi() if library is None else await self.library_modes.ai_of(library)

    async def configured(
        self, library: str | None, ai: LibraryAi | None = None
    ) -> frozenset[ModelRole]:
        """Find the roles with profiles, without loading thinking levels.

        Args:
            library: Library ID or ``None`` for the instance.
            ai: Overrides about to be stored, or ``None`` to read the current ones.

        Returns:
            The available roles, empty with AI off.
        """
        overrides = await self._overrides(library, ai)
        found: set[ModelRole] = set()
        for binding in self.without_stored_thinking(overrides).all():
            if await self.profile(binding.ref.profile) is not None:
                found.add(binding.role)
        return frozenset(found)

    async def _resolve(
        self, role: ModelRole, bindings: RoleBindings
    ) -> tuple[RoleBinding, ProviderProfile] | None:
        """Pair the effective binding with the current profile.

        Args:
            role: The requested role.
            bindings: Role snapshot for this lookup.

        Returns:
            The binding and profile, or ``None`` if either is missing.
        """
        binding = bindings.get(role)
        if binding is None:
            return None
        profile = await self.profile(binding.ref.profile)
        return None if profile is None else (binding, profile)

    async def profile_for(
        self, role: ModelRole, library: str | None, ai: LibraryAi | None = None
    ) -> tuple[ModelRef, ProviderProfile] | None:
        """Look up a model and profile without reading stored thinking levels.

        Args:
            role: The role.
            library: Library ID or ``None`` for instance scope.
            ai: The library's overrides when already known.

        Returns:
            The model and profile, or ``None`` when the role does not resolve.
        """
        overrides = await self._overrides(library, ai)
        found = await self._resolve(role, self.without_stored_thinking(overrides))
        return None if found is None else (found[0].ref, found[1])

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
        found = await self._resolve(role, await self.with_stored_thinking(library))
        if found is None:
            return None
        binding, profile = found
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
        profile = await self.profile(ref.profile)
        return await check_model(self.factory, profile, binding_role, ref, thinking)
