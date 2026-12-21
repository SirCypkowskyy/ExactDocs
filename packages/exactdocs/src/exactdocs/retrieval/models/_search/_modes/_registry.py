"""The modes this instance can run now, and how a search's mode is chosen among them."""

from dataclasses import dataclass, replace

from exactdocs.retrieval.constants._modes import DEFAULT_MODE_ORDER
from exactdocs.retrieval.errors import ModeNotAllowedError, UnavailableModeError
from exactdocs.retrieval.models._providers import ModelRole
from exactdocs.retrieval.models._search._modes._choice import ModeChoice
from exactdocs.retrieval.models._search._modes._fallback import FallbackReason
from exactdocs.retrieval.models._search._modes._kinds import ModeSource, RetrievalMode


@dataclass(frozen=True, slots=True, kw_only=True)
class ModeRegistry:
    """The modes this instance can run now: a pipeline is built for it and its roles are set.

    A configured mode that is no longer available (its role was removed, or the vector store
    cannot be loaded) never fails a search: it falls back with ``mode_unavailable`` or
    ``vector_store_unavailable``. Only a mode the caller asks for fails.
    """

    roles: frozenset[ModelRole]
    """The model roles configured now."""
    pipelines: frozenset[RetrievalMode]
    """The modes this build has a pipeline for; BM25 always."""
    vector_store: bool = True
    """The vector store can search here; without it no mode that ``needs_vectors`` runs."""
    defaults: tuple[RetrievalMode, ...] = tuple(RetrievalMode(m) for m in DEFAULT_MODE_ORDER)
    """The modes a search may default to, best first (``DEFAULT_MODE_ORDER``); BM25 last."""
    allowed: frozenset[RetrievalMode] | None = None
    """The modes the account searching may use (``allowed_modes``, #731); ``None``: every mode.
    BM25 is always allowed."""

    def is_allowed(self, mode: RetrievalMode) -> bool:
        """Say whether the account searching may use ``mode``.

        Args:
            mode: The mode to check.

        Returns:
            True without a limit, for BM25, and for a mode the account's rules list.
        """
        return self.allowed is None or mode is RetrievalMode.BM25 or mode in self.allowed

    def usable(self) -> tuple[RetrievalMode, ...]:
        """List the modes the account searching may name now.

        Returns:
            The modes that can run and are allowed, in ``RetrievalMode`` order (BM25 first).
        """
        return tuple(m for m in self.available() if self.is_allowed(m))

    def missing_roles(self, mode: RetrievalMode) -> tuple[ModelRole, ...]:
        """Name the roles ``mode`` needs that are not configured.

        Args:
            mode: The mode to check.

        Returns:
            The missing roles, in ``ModelRole`` order; empty when none is missing.
        """
        return tuple(r for r in ModelRole if r in mode.roles - self.roles)

    def blocked_by_vector_store(self, mode: RetrievalMode) -> bool:
        """Say whether only the vector store keeps ``mode`` from running.

        Args:
            mode: The mode to check.

        Returns:
            True when it has a pipeline and its roles, but needs the vector store, which is down.
        """
        return (
            mode in self.pipelines
            and not self.missing_roles(mode)
            and mode.needs_vectors
            and not self.vector_store
        )

    def is_available(self, mode: RetrievalMode) -> bool:
        """Say whether ``mode`` can run now.

        Args:
            mode: The mode to check.

        Returns:
            True when it has a pipeline, every role it needs and, if it needs one, the vector store.
        """
        return (
            mode in self.pipelines
            and not self.missing_roles(mode)
            and (self.vector_store or not mode.needs_vectors)
        )

    def available(self) -> tuple[RetrievalMode, ...]:
        """List the modes that can run now.

        Returns:
            The available modes, in ``RetrievalMode`` order (BM25 first).
        """
        return tuple(m for m in RetrievalMode if self.is_available(m))

    def best(self) -> RetrievalMode:
        """Pick the default when nothing is set: the first of ``defaults`` that can run.

        Only modes the eval suite made eligible are defaults (``DEFAULT_MODE_ORDER``): today
        BM25 alone, so hybrid runs only when a call, an account, a library or the instance
        chooses it.

        Returns:
            The best default that can run and that the account searching may use.
        """
        return next(m for m in self.defaults if self.is_available(m) and self.is_allowed(m))

    def check(self, name: str) -> RetrievalMode:
        """Turn a mode name (any letter case) into a mode that can run now.

        Args:
            name: The mode as a caller or an admin wrote it.

        Returns:
            The mode.

        Raises:
            UnavailableModeError: The name is unknown, or the mode cannot run now.
            ModeNotAllowedError: The account searching may not use the mode.
        """
        available = [m.value for m in self.usable()]
        try:
            mode = RetrievalMode(name.strip().lower())
        except ValueError:
            raise UnavailableModeError(name, available, []) from None
        if not self.is_allowed(mode):
            raise ModeNotAllowedError(name, available)
        if not self.is_available(mode):
            missing = [r.value for r in self.missing_roles(mode)]
            raise UnavailableModeError(
                name, available, missing, vector_store=not self.blocked_by_vector_store(mode)
            )
        return mode

    def _skipped(self, mode: RetrievalMode) -> FallbackReason:
        """Say why a configured mode cannot run.

        Args:
            mode: The account's, the library's or the instance's mode, not usable now.

        Returns:
            ``mode_not_allowed`` when the account searching may not use it,
            ``vector_store_unavailable`` when only the vector store is missing, else
            ``mode_unavailable``.
        """
        if not self.is_allowed(mode):
            return FallbackReason.MODE_NOT_ALLOWED
        if self.blocked_by_vector_store(mode):
            return FallbackReason.VECTOR_STORE_UNAVAILABLE
        return FallbackReason.MODE_UNAVAILABLE

    def choose(
        self,
        *,
        asked: str | None,
        library: RetrievalMode | None,
        instance: RetrievalMode | None,
        account: RetrievalMode | None = None,
    ) -> ModeChoice:
        """Pick the mode: the call's, else the account's, the library's, the instance's, the best.

        Every step counts only when the mode can run and the account searching may use it
        (``allowed``).

        Args:
            asked: The mode the call asked for, if any.
            library: The library's setting, if any.
            instance: The instance's setting, if any.
            account: The default the account searching chose for itself, if any (#731).

        Returns:
            The choice; ``fallback_reason`` says why a setting was skipped (the first one
            skipped: ``mode_not_allowed``, ``mode_unavailable``...), or
            ``vector_store_unavailable`` when the best mode would have been a hybrid one but the
            vector store is down. A call that asks for a mode that cannot run, or that the
            account may not use, fails (``check``).
        """
        rerank = ModelRole.RERANKER in self.roles
        if asked is not None:
            mode = self.check(asked)
            return ModeChoice(
                mode=mode, rerank=rerank, source=ModeSource.CALL, cheaper=self.cheaper_than(mode)
            )
        reason: FallbackReason | None = None
        source, wanted = ModeSource.DEFAULT, None
        settings = (
            (account, ModeSource.ACCOUNT),
            (library, ModeSource.LIBRARY),
            (instance, ModeSource.INSTANCE),
        )
        for setting, named_by in settings:
            if setting is None:
                continue
            if source is ModeSource.DEFAULT:  # the first setting is what the search set out to run
                source = named_by
            if self.is_available(setting) and self.is_allowed(setting):
                return ModeChoice(
                    mode=setting,
                    rerank=rerank,
                    fallback_reason=reason,
                    source=source,
                    wanted=wanted,
                    cheaper=self.cheaper_than(setting),
                )
            reason = reason or self._skipped(setting)
            wanted = wanted or setting
        best = self.best()
        if reason is None and not self.vector_store:
            with_store = replace(self, vector_store=True)
            if with_store.best() != best:
                reason = FallbackReason.VECTOR_STORE_UNAVAILABLE
                wanted = with_store.best()
        return ModeChoice(
            mode=best,
            rerank=rerank,
            fallback_reason=reason,
            source=source,
            wanted=wanted,
            cheaper=self.cheaper_than(best),
        )

    def cheaper_than(self, mode: RetrievalMode) -> RetrievalMode:
        """Pick what answers when a budget or the rate limit skips ``mode``'s LLM step.

        HyDE without its hypothetical answer is hybrid search, whether or not hybrid is a
        default; any other mode falls to the best default that needs no LLM.

        Args:
            mode: The mode chosen.

        Returns:
            The mode without the LLM step.
        """
        no_llm = self.without_llm()
        hybrid = RetrievalMode.HYBRID
        if (
            mode is RetrievalMode.HYBRID_HYDE
            and no_llm.is_available(hybrid)
            and self.is_allowed(hybrid)
        ):
            return hybrid
        return no_llm.best()

    def without_llm(self) -> ModeRegistry:
        """Return the registry as it would be with no LLM: what a budget leaves to run.

        Returns:
            The same registry without the ``llm`` and ``judge`` roles.
        """
        return replace(self, roles=self.roles - {ModelRole.LLM, ModelRole.JUDGE})
