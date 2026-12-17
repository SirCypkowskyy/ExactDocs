"""What the use cases of every topic share, built once: indexes, AI services, caches and modes."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._inputs import (
    Agents,
    CatalogReads,
    IndexStores,
    ModelProviders,
    SearchPolicy,
    Spending,
)
from exactdocs.retrieval.module._shared._ai import AiServices
from exactdocs.retrieval.module._shared._backends import Backends
from exactdocs.retrieval.module._shared._caches import Caches
from exactdocs.retrieval.module._shared._modes import retrieval_modes
from exactdocs.retrieval.module._shared._pipelines import built_pipelines
from exactdocs.retrieval.ports.driven import SearchTracer
from exactdocs.retrieval.use_cases import RetrievalModes, UntracedSearches
from exactdocs_kernel import Clock, SystemClock


@dataclass(frozen=True, slots=True, kw_only=True)
class Foundation:
    """The shared objects. Each exists once, so every use case sees the same spend and caches."""

    backends: Backends
    """The indexes, with the external backends wrapped around them."""
    services: AiServices
    """The providers, the spend and the embedding runs."""
    caches: Caches
    """The answer caches and their prune."""
    modes: RetrievalModes
    """The retrieval modes every search goes through."""
    tracer: SearchTracer
    """Observes every search and its stages."""
    clock: Clock
    """The time."""

    @classmethod
    def build(
        cls,
        *,
        catalog: CatalogReads,
        stores: IndexStores,
        policy: SearchPolicy,
        providers: ModelProviders,
        spending: Spending,
        agents: Agents,
        clock: Clock | None,
        tracer: SearchTracer | None,
    ) -> Self:
        """Build the shared objects in the order they need each other.

        Args:
            catalog: What retrieval reads from the catalog.
            stores: The chunks, indexes and external backends.
            policy: The library modes, mode rules and ranking choices.
            providers: The AI providers and embedding settings.
            spending: The spend ledger, prices and limits.
            agents: The LLM writers and their caches.
            clock: The time; the system clock without it.
            tracer: Observes every search; nothing is recorded without it.

        Returns:
            The shared objects (``TypeError`` for a ``stores.vector_backend`` without
            ``stores.vectors`` and ``stores.stored_vectors``).
        """
        backends = Backends.build(stores)
        clock = clock or SystemClock()
        tracer = tracer or UntracedSearches()
        services = AiServices.build(
            providers=providers,
            spending=spending,
            catalog=catalog,
            policy=policy,
            backends=backends,
            clock=clock,
        )
        caches = Caches.build(agents=agents, providers=providers, services=services, clock=clock)
        built = built_pipelines(
            backends=backends,
            services=services,
            caches=caches,
            agents=agents,
            catalog=catalog,
            providers=providers,
            tracer=tracer,
        )
        modes = retrieval_modes(
            policy=policy, providers=providers, services=services, backends=backends, built=built
        )
        return cls(
            backends=backends,
            services=services,
            caches=caches,
            modes=modes,
            tracer=tracer,
            clock=clock,
        )
