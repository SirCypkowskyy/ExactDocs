"""RET-06 / MCP-05: the retrieval mode is chosen per call, library and instance, from what is
configured, and a mode that cannot run fails clearly (or falls back, when nobody asked for it).
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field, replace

import pytest

from databases import SQL_BACKENDS
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.adapters.driven.memory import (
    InMemoryChunkRepository,
    InMemoryDefaultVersions,
    InMemoryLibraries,
    InMemoryLibraryModes,
    InMemoryModeSettings,
    InMemorySearchIndex,
    InMemoryVectorIndex,
    StaticSearchers,
)
from exactdocs.retrieval.adapters.driven.sqlite import SqliteLibraryModes, SqliteModeSettings
from exactdocs.retrieval.adapters.driven.static_model_roles import StaticModelRoles
from exactdocs.retrieval.dtos import (
    ArticleChunksIn,
    ChunkIn,
    ForgetLibraryCommand,
    GetAccountRetrievalQuery,
    GetLibraryRetrievalQuery,
    IndexManifestCommand,
    ListModeRulesQuery,
    QueryDocsQuery,
    RemoveModeRuleCommand,
    RetrievalOut,
    SaveModeRuleCommand,
    SearchAllQuery,
    SearchDocsQuery,
    SetAccountRetrievalCommand,
    SetLibraryRetrievalCommand,
)
from exactdocs.retrieval.errors import (
    ConfiguredModeRuleError,
    InvalidModeRuleError,
    ModeNotAllowedError,
    UnavailableModeError,
    UnknownLibraryError,
    UnknownModeRuleError,
)
from exactdocs.retrieval.kinds import AccountRole, ModeRuleKind
from exactdocs.retrieval.models import (
    CatalogLibrary,
    DocTarget,
    FallbackReason,
    LibraryAi,
    ManifestStatus,
    ModeChoice,
    ModelRole,
    ModeRegistry,
    ModeRule,
    ModeSource,
    PipelineAnswer,
    PipelineRequest,
    RerankWith,
    RetrievalMode,
    SearchableVersion,
    Searcher,
    SourceHost,
)
from exactdocs.retrieval.module import (
    CatalogReads,
    IndexStores,
    ModelProviders,
    RetrievalModule,
    SearchPolicy,
)
from exactdocs.retrieval.ports.driven import LibraryModes, ModeSettings, RetrievalPipeline
from exactdocs.retrieval.use_cases import Bm25Pipeline
from exactdocs.retrieval.use_cases._modes import allowed_modes

LIB = "/acme/payments"
EMBEDDING, RERANKER, LLM = ModelRole.EMBEDDING, ModelRole.RERANKER, ModelRole.LLM
BM25, VECTOR, HYBRID, HYDE, AGENTIC = (
    RetrievalMode.BM25,
    RetrievalMode.VECTOR,
    RetrievalMode.HYBRID,
    RetrievalMode.HYBRID_HYDE,
    RetrievalMode.AGENTIC,
)
EVERY_PIPELINE = frozenset(RetrievalMode)


def _version(ref: str, manifest: str) -> SearchableVersion:
    return SearchableVersion(
        library=LIB,
        version=ref,
        manifest_id=manifest,
        commit_sha=manifest[-1] * 40,
        repository_url="https://github.com/acme/payments",
        host=SourceHost.GITHUB,
    )


@dataclass(slots=True)
class FakeVersions:
    by_ref: dict[str, SearchableVersion]

    async def find(self, library: str, ref: str | None) -> SearchableVersion | None:
        if library.lower() != LIB:
            return None
        return self.by_ref.get(ref or "v2")

    async def active_id(self, target: DocTarget) -> str | None:
        del target
        return None

    async def statuses(self, manifest_ids: object) -> dict[str, ManifestStatus]:
        del manifest_ids
        return {}


@dataclass(slots=True)
class FakePipeline:
    """Answers as ``mode`` with the BM25 hits of the requested version, and records requests."""

    mode: RetrievalMode
    bm25: RetrievalPipeline
    requests: list[PipelineRequest] = field(default_factory=list)
    falls_back: FallbackReason | None = None

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        self.requests.append(request)
        found = await self.bm25.run(request)
        return PipelineAnswer(
            mode=BM25 if self.falls_back else self.mode,
            hits=found.hits,
            candidates=found.candidates,
            reranked=0,  # reranking runs after the pipeline (tests/retrieval/test_reranking.py)
            complete=found.complete,
            fallback_reason=self.falls_back,
        )


@dataclass(slots=True)
class MutableRoles:
    """Roles the test changes while the module runs, as the provider configuration does.

    A library in ``ai_off`` gets no role at all, as a library with AI off does.
    """

    roles: set[ModelRole]
    ai_off: set[str] = field(default_factory=set)

    async def configured(
        self, library: str | None, ai: LibraryAi | None = None
    ) -> frozenset[ModelRole]:
        off = (library is not None and library.casefold() in self.ai_off) or (
            ai is not None and not ai.enabled
        )
        return frozenset() if off else frozenset(self.roles)


@dataclass(slots=True)
class World:
    module: RetrievalModule
    roles: set[ModelRole]
    ai_off: set[str]
    """Case-folded IDs of libraries with AI off."""
    pipelines: dict[RetrievalMode, FakePipeline]


def _chunk(heading: str, content: str) -> ChunkIn:
    return ChunkIn(
        heading_path=[heading],
        occurrence_index=0,
        content=content,
        content_hash=f"h-{heading}",
        anchor=heading.lower(),
    )


async def _build(
    *roles: ModelRole,
    instance: RetrievalMode | None = None,
    library_modes: LibraryModes | None = None,
    vector_store: bool | None = None,
    searcher: Searcher | None = None,
    mode_settings: ModeSettings | None = None,
    mode_rules: tuple[ModeRule, ...] = (),
) -> World:
    """Build the module; ``vector_store`` adds a vector index that can (or cannot) search."""
    chunks = InMemoryChunkRepository()
    index = InMemorySearchIndex(chunks=chunks)
    fakes = {
        m: FakePipeline(mode=m, bm25=Bm25Pipeline(search=index)) for m in (HYBRID, HYDE, AGENTIC)
    }
    versions = FakeVersions({"v1": _version("v1", "m1"), "v2": _version("v2", "m2")})
    configured = set(roles)
    ai_off: set[str] = set()
    module = RetrievalModule.build(
        catalog=CatalogReads(
            defaults=InMemoryDefaultVersions(),
            libraries=InMemoryLibraries(
                libraries=[
                    CatalogLibrary(
                        id=LIB,
                        title="Payments",
                        description="",
                        source_url="https://github.com/acme/payments",
                        default_version="v2",
                        versions=("v1", "v2"),
                        version_count=2,
                    )
                ]
            ),
            searchable=versions,
            manifests=versions,
        ),
        stores=IndexStores(
            chunks=chunks,
            search=index,
            maintenance=index,
            vectors=None
            if vector_store is None
            else InMemoryVectorIndex(chunks=chunks, can_search=vector_store),
        ),
        policy=SearchPolicy(
            library_modes=library_modes or InMemoryLibraryModes(),
            instance_mode=instance,
            pipelines=fakes,
            searchers=StaticSearchers(searcher=searcher),
            mode_settings=mode_settings or InMemoryModeSettings(),
            mode_rules=mode_rules,
        ),
        providers=ModelProviders(roles=MutableRoles(configured, ai_off)),
    )
    for manifest, ref, text in [("m1", "v1", "retry_policy is old"), ("m2", "v2", "Use a token.")]:
        await module.index_manifest(
            IndexManifestCommand(
                manifest_id=manifest,
                library=LIB,
                ref=ref,
                config_hash="cfg",
                articles=[
                    ArticleChunksIn(
                        path="docs/guide.md", blob_sha=f"b-{ref}", chunks=[_chunk("Guide", text)]
                    )
                ],
            )
        )
    return World(module=module, roles=configured, ai_off=ai_off, pipelines=fakes)


async def _mode_of(world: World, mode: str | None = None, ref: str | None = None) -> object:
    result = await world.module.search_docs(
        SearchDocsQuery(library=LIB, ref=ref, query="token", mode=mode)
    )
    return result.retrieval.mode, result.retrieval.fallback_reason


# ---------------------------------------------------------------- the registry


@pytest.mark.parametrize(
    ("roles", "available"),
    [
        (set(), [BM25]),
        ({RERANKER}, [BM25]),
        ({LLM}, [BM25, AGENTIC]),
        ({EMBEDDING}, [BM25, VECTOR, HYBRID]),
        ({EMBEDDING, LLM}, [BM25, VECTOR, HYBRID, HYDE, AGENTIC]),
    ],
)
def test_the_configured_roles_decide_which_modes_are_available(
    roles: set[ModelRole], available: list[RetrievalMode]
) -> None:
    registry = ModeRegistry(roles=frozenset(roles), pipelines=EVERY_PIPELINE)

    assert list(registry.available()) == available


@pytest.mark.parametrize("roles", [set(), {LLM}, {EMBEDDING}, {EMBEDDING, LLM, RERANKER}])
def test_the_default_is_bm25_until_the_eval_suite_makes_another_mode_one(
    roles: set[ModelRole],
) -> None:
    registry = ModeRegistry(roles=frozenset(roles), pipelines=EVERY_PIPELINE)

    assert registry.best() is BM25


@pytest.mark.parametrize(
    ("roles", "best"),
    [(set(), BM25), ({LLM}, BM25), ({EMBEDDING}, HYBRID), ({EMBEDDING, LLM, RERANKER}, HYDE)],
)
def test_the_default_is_the_first_eligible_mode_available_and_never_agentic(
    roles: set[ModelRole], best: RetrievalMode
) -> None:
    eligible = (HYDE, HYBRID, BM25)  # as if the eval suite had made both hybrid modes defaults
    registry = ModeRegistry(roles=frozenset(roles), pipelines=EVERY_PIPELINE, defaults=eligible)

    assert registry.best() is best


def test_reranking_is_a_flag_on_top_of_any_mode() -> None:
    registry = ModeRegistry(roles=frozenset({RERANKER}), pipelines=EVERY_PIPELINE)

    choice = registry.choose(asked=None, library=None, instance=None)

    assert (choice.mode, choice.rerank) == (BM25, True)


def test_a_mode_without_a_pipeline_is_not_available_even_with_its_roles() -> None:
    registry = ModeRegistry(roles=frozenset({EMBEDDING}), pipelines=frozenset({BM25}))

    with pytest.raises(UnavailableModeError) as error:
        registry.check("hybrid")

    assert (registry.available(), error.value.missing_roles) == ((BM25,), [])


def test_hyde_names_every_missing_role() -> None:
    registry = ModeRegistry(roles=frozenset(), pipelines=EVERY_PIPELINE)

    with pytest.raises(UnavailableModeError, match="embedding and llm roles") as error:
        registry.check("hybrid_hyde")

    assert error.value.missing_roles == ["embedding", "llm"]


# ---------------------------------------------------------------- precedence


async def test_the_call_wins_over_the_library_and_the_instance() -> None:
    world = await _build(EMBEDDING, LLM, instance=HYDE)
    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))

    assert await _mode_of(world, "bm25") == (BM25, None)


async def test_the_library_wins_over_the_instance() -> None:
    world = await _build(EMBEDDING, LLM, instance=BM25)
    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))

    assert await _mode_of(world) == (HYBRID, None)


async def test_the_instance_wins_over_the_best_available() -> None:
    world = await _build(EMBEDDING, LLM, instance=BM25)

    assert await _mode_of(world) == (BM25, None)


async def test_with_nothing_set_bm25_answers_whatever_is_configured() -> None:
    world = await _build(EMBEDDING, LLM)

    assert await _mode_of(world) == (BM25, None)


async def test_hybrid_is_not_a_default_until_the_eval_suite_makes_it_one() -> None:
    world = await _build(EMBEDDING)

    assert await _mode_of(world) == (BM25, None)
    assert await _mode_of(world, "hybrid") == (HYBRID, None)


async def test_with_nothing_configured_it_is_bm25() -> None:
    world = await _build()

    assert await _mode_of(world) == (BM25, None)


async def test_the_mode_is_asked_in_any_letter_case() -> None:
    world = await _build(LLM)

    assert await _mode_of(world, " Agentic ") == (AGENTIC, None)


# ---------------------------------------------------------------- unavailable modes


async def test_asking_for_an_unavailable_mode_fails_naming_the_missing_role() -> None:
    world = await _build()

    with pytest.raises(UnavailableModeError) as error:
        await _mode_of(world, "hybrid")

    assert error.value.code == "mode_unavailable"
    assert error.value.missing_roles == ["embedding"]
    assert "needs the embedding role" in str(error.value)
    assert "available modes: bm25" in str(error.value)


async def test_asking_for_an_unknown_mode_fails_listing_the_available_ones() -> None:
    world = await _build(EMBEDDING)

    with pytest.raises(UnavailableModeError, match="available modes: bm25, hybrid") as error:
        await _mode_of(world, "semantic")

    assert error.value.missing_roles == []


async def test_a_library_mode_whose_role_was_removed_falls_back_and_says_why() -> None:
    world = await _build(EMBEDDING, instance=BM25)
    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))
    world.roles.clear()  # the operator removed the embedding model

    assert await _mode_of(world) == (BM25, FallbackReason.MODE_UNAVAILABLE)


async def test_an_instance_mode_that_cannot_run_falls_back_to_the_best_and_says_why() -> None:
    world = await _build(instance=HYBRID)

    assert await _mode_of(world) == (BM25, FallbackReason.MODE_UNAVAILABLE)


async def test_a_pipeline_that_answers_with_a_cheaper_mode_says_why() -> None:
    world = await _build(EMBEDDING, instance=HYBRID)
    world.pipelines[HYBRID].falls_back = FallbackReason.EMBEDDING_IN_PROGRESS

    assert await _mode_of(world) == (BM25, FallbackReason.EMBEDDING_IN_PROGRESS)


# ---------------------------------------------------------------- what the result reports


async def test_a_reranker_role_that_builds_no_reranker_keeps_the_order_and_says_why() -> None:
    # The role is set, but resolves to no profile; hybrid is chosen (it is no default).
    world = await _build(EMBEDDING, RERANKER, instance=HYBRID)

    result = await world.module.search_docs(SearchDocsQuery(library=LIB, query="token"))

    assert (result.retrieval.mode, bool(result.coverage.reranked)) == (HYBRID, False)
    assert result.retrieval.fallback_reason is FallbackReason.RERANKER_FAILED
    assert (result.coverage.reranked, len(result.results)) == (0, 1)


# ---------------------------------------------------------------- how the search ran (#730)


async def _ran(world: World, mode: str | None = None) -> dict[str, object]:
    result = await world.module.search_docs(SearchDocsQuery(library=LIB, query="token", mode=mode))
    return result.retrieval.model_dump(mode="json")


async def test_the_result_names_who_chose_the_mode() -> None:
    world = await _build(EMBEDDING, LLM)
    assert (await _ran(world))["source"] == "default"

    world = await _build(EMBEDDING, LLM, instance=HYDE)
    assert (await _ran(world))["source"] == "instance"

    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))
    assert (await _ran(world))["source"] == "library"
    assert (await _ran(world, "bm25"))["source"] == "call"


async def test_a_search_that_ran_as_chosen_reports_nothing_else() -> None:
    world = await _build()

    assert await _ran(world) == {
        "mode": "bm25",
        "source": "default",
        "steps": [{"step": "full_text"}],
    }


async def test_a_skipped_setting_is_named_with_who_set_it_and_why_it_was_skipped() -> None:
    world = await _build(EMBEDDING, instance=BM25)
    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))
    world.roles.clear()  # the operator removed the embedding model

    assert await _ran(world) == {
        "mode": "bm25",
        "source": "library",
        "steps": [{"step": "full_text"}],
        "wanted": "hybrid",
        "fallback_reason": "mode_unavailable",
    }


async def test_a_pipeline_that_answers_with_a_cheaper_mode_names_the_mode_chosen() -> None:
    world = await _build(EMBEDDING, instance=HYBRID)
    world.pipelines[HYBRID].falls_back = FallbackReason.EMBEDDING_IN_PROGRESS

    ran = await _ran(world)

    assert (ran["mode"], ran["source"], ran["wanted"]) == ("bm25", "instance", "hybrid")
    assert ran["fallback_reason"] == "embedding_in_progress"


MODELS = {EMBEDDING: "embed-1", LLM: "chat-1", RERANKER: "rank-1", ModelRole.JUDGE: "judge-1"}


@pytest.mark.parametrize(
    ("mode", "steps"),
    [
        (BM25, [{"step": "full_text"}]),
        (VECTOR, [{"step": "vectors", "model": "embed-1"}]),
        (
            HYBRID,
            [{"step": "full_text"}, {"step": "vectors", "model": "embed-1"}, {"step": "fusion"}],
        ),
        (
            HYDE,
            [
                {"step": "hyde", "model": "chat-1"},
                {"step": "full_text"},
                {"step": "vectors", "model": "embed-1"},
                {"step": "fusion"},
            ],
        ),
        (AGENTIC, [{"step": "explorer", "model": "chat-1"}]),
    ],
)
def test_each_mode_lists_its_steps_with_the_models_that_ran_them(
    mode: RetrievalMode, steps: list[dict[str, str]]
) -> None:
    choice = ModeChoice(mode=mode, rerank=False, source=ModeSource.CALL, models=MODELS)

    ran = RetrievalOut.of(choice, mode, reason=None).model_dump(mode="json")

    assert ran == {"mode": mode.value, "source": "call", "steps": steps}


@pytest.mark.parametrize(
    ("reranker", "step"),
    [
        (RerankWith.CROSS_ENCODER, {"step": "rerank", "model": "rank-1"}),
        (RerankWith.JUDGE, {"step": "judge", "model": "judge-1"}),
        (None, {"step": "rerank"}),  # a backend's own reranker: no role of ours ran it
    ],
)
def test_what_reranked_is_the_last_step(reranker: RerankWith | None, step: dict[str, str]) -> None:
    choice = ModeChoice(mode=BM25, rerank=True, reranker=reranker, models=MODELS)

    ran = RetrievalOut.of(choice, BM25, reason=None, reranked=True).model_dump(mode="json")

    assert ran["steps"] == [{"step": "full_text"}, step]


def test_a_reranker_that_did_not_answer_is_no_step_and_the_reason_says_so() -> None:
    choice = ModeChoice(mode=BM25, rerank=True, reranker=RerankWith.CROSS_ENCODER, models=MODELS)

    ran = RetrievalOut.of(choice, BM25, reason=FallbackReason.RERANKER_TIMEOUT)

    assert ran.model_dump(mode="json") == {
        "mode": "bm25",
        "source": "default",
        "steps": [{"step": "full_text"}],
        "fallback_reason": "reranker_timeout",  # no `wanted`: the mode chosen answered
    }


def test_a_cached_agentic_answer_names_the_cache_and_no_explorer() -> None:
    choice = ModeChoice(mode=AGENTIC, rerank=False, source=ModeSource.LIBRARY, models=MODELS)

    ran = RetrievalOut.of(choice, AGENTIC, reason=None, cache_hit=True)

    assert ran.model_dump(mode="json")["steps"] == [{"step": "answer_cache"}]


def test_a_limit_that_skips_the_llm_step_keeps_the_mode_that_was_chosen() -> None:
    registry = ModeRegistry(roles=frozenset({EMBEDDING, LLM}), pipelines=EVERY_PIPELINE)
    choice = registry.choose(asked="hybrid_hyde", library=None, instance=None)

    cheaper = choice.without_llm(FallbackReason.LLM_BUDGET_REACHED)

    assert (cheaper.mode, cheaper.wanted, cheaper.source) == (HYBRID, HYDE, ModeSource.CALL)


async def test_the_instance_lists_the_modes_its_own_roles_can_run() -> None:
    world = await _build(EMBEDDING, LLM)
    assert (await world.module.list_modes()).modes == [BM25, HYBRID, HYDE, AGENTIC]

    world.roles.discard(LLM)
    assert (await world.module.list_modes()).modes == [BM25, HYBRID]  # read at every call


async def test_every_mode_gets_the_one_version_asked_for_and_nothing_from_another() -> None:
    world = await _build(EMBEDDING, LLM)

    result = await world.module.search_docs(
        SearchDocsQuery(library=LIB, ref="v2", query="retry_policy", mode="hybrid_hyde")
    )

    asked = world.pipelines[HYDE].requests
    assert [r.version.version for r in asked] == ["v2"]
    assert (result.version, result.results) == ("v2", [])


async def test_query_docs_uses_the_library_mode() -> None:
    world = await _build(LLM)
    await world.module.set_library_retrieval(
        SetLibraryRetrievalCommand(library=LIB, mode="agentic")
    )

    result = await world.module.query_docs(QueryDocsQuery(library_id=LIB, query="token"))

    assert result.retrieval_mode is AGENTIC
    assert [r.version.version for r in world.pipelines[AGENTIC].requests] == ["v2"]


# ---------------------------------------------------------------- the library setting


async def test_a_library_mode_is_validated_against_what_is_configured() -> None:
    world = await _build()

    with pytest.raises(UnavailableModeError, match="needs the embedding role"):
        await world.module.set_library_retrieval(
            SetLibraryRetrievalCommand(library=LIB, mode="hybrid")
        )

    shown = await world.module.get_library_retrieval(GetLibraryRetrievalQuery(library=LIB))
    assert shown.mode is None


async def test_a_library_mode_is_shown_with_the_mode_searches_use_now() -> None:
    world = await _build(EMBEDDING, RERANKER, instance=BM25)

    shown = await world.module.set_library_retrieval(
        SetLibraryRetrievalCommand(library="/ACME/Payments", mode="HYBRID")
    )

    assert shown.library == LIB
    assert (shown.mode, shown.instance_mode, shown.effective_mode) == (HYBRID, BM25, HYBRID)
    assert shown.available_modes == [BM25, HYBRID]
    assert shown.configured_roles == [EMBEDDING, RERANKER]


async def test_clearing_a_library_mode_gives_the_instance_mode_back() -> None:
    world = await _build(EMBEDDING, instance=BM25)
    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))

    shown = await world.module.set_library_retrieval(
        SetLibraryRetrievalCommand(library=LIB, mode="")
    )

    assert (shown.mode, shown.effective_mode) == (None, BM25)
    assert await _mode_of(world) == (BM25, None)


async def test_a_library_that_does_not_exist_has_no_setting() -> None:
    world = await _build()

    with pytest.raises(UnknownLibraryError):
        await world.module.set_library_retrieval(
            SetLibraryRetrievalCommand(library="/acme/nothing", mode="bm25")
        )
    with pytest.raises(UnknownLibraryError):
        await world.module.get_library_retrieval(GetLibraryRetrievalQuery(library="/acme/nothing"))


# ---------------------------------------------------------------- the store (adapter contract)


@pytest.fixture(params=["memory", *SQL_BACKENDS])
async def library_modes(request: pytest.FixtureRequest) -> AsyncIterator[LibraryModes]:
    if request.param == "memory":
        yield InMemoryLibraryModes()
        return
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
    container = Container.build(Settings())
    async with container.running(jobs=False):
        yield SqliteLibraryModes(engine=container.engine)


async def test_a_stored_mode_is_found_in_any_letter_case(library_modes: LibraryModes) -> None:
    await library_modes.save("/Acme/Payments", HYBRID, LibraryAi())

    assert await library_modes.mode_of("/acme/PAYMENTS") is HYBRID
    assert await library_modes.mode_of("/acme/other") is None


async def test_a_stored_mode_is_replaced_and_removed(library_modes: LibraryModes) -> None:
    await library_modes.save(LIB, HYBRID, LibraryAi())
    await library_modes.save(LIB, AGENTIC, LibraryAi())
    assert await library_modes.mode_of(LIB) is AGENTIC

    await library_modes.save(LIB, None, LibraryAi())

    assert await library_modes.mode_of(LIB) is None


async def test_the_static_roles_are_what_the_test_set() -> None:
    assert await StaticModelRoles(roles=frozenset({LLM})).configured(LIB) == {LLM}


async def test_a_forgotten_library_has_no_mode(library_modes: LibraryModes) -> None:
    await library_modes.save("/Acme/Payments", HYBRID, LibraryAi())
    await library_modes.save("/acme/other", AGENTIC, LibraryAi())

    await library_modes.forget("/acme/PAYMENTS")
    await library_modes.forget("/acme/never-set")  # nothing stored: nothing happens

    assert await library_modes.mode_of(LIB) is None
    assert await library_modes.mode_of("/acme/other") is AGENTIC


async def test_forgetting_a_removed_library_drops_its_mode() -> None:
    world = await _build(EMBEDDING, LLM)
    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="bm25"))

    await world.module.forget_library(ForgetLibraryCommand(library=LIB))

    shown = await world.module.get_library_retrieval(GetLibraryRetrievalQuery(library=LIB))
    assert (shown.mode, shown.effective_mode) == (None, BM25)


# ---------------------------------------------------------------- roles per library


async def test_a_library_with_ai_off_searches_with_bm25_and_no_reranker() -> None:
    world = await _build(EMBEDDING, LLM, RERANKER)
    world.ai_off.add(LIB)

    result = await world.module.search_docs(SearchDocsQuery(library=LIB, query="token"))

    assert (result.retrieval.mode, bool(result.coverage.reranked)) == (BM25, False)
    assert not world.pipelines[HYDE].requests


async def test_a_library_with_ai_off_cannot_be_given_an_ai_mode_or_ask_for_one() -> None:
    world = await _build(EMBEDDING)
    world.ai_off.add(LIB)

    with pytest.raises(UnavailableModeError, match="needs the embedding role"):
        await world.module.set_library_retrieval(
            SetLibraryRetrievalCommand(library=LIB, mode="hybrid")
        )
    with pytest.raises(UnavailableModeError, match="needs the embedding role"):
        await _mode_of(world, "hybrid")
    shown = await world.module.get_library_retrieval(GetLibraryRetrievalQuery(library=LIB))
    assert (shown.available_modes, shown.configured_roles) == ([BM25], [])


# ---------------------------------------------------------------- the vector store


def test_without_the_vector_store_no_hybrid_mode_is_available() -> None:
    registry = ModeRegistry(
        roles=frozenset({EMBEDDING, LLM}), pipelines=EVERY_PIPELINE, vector_store=False
    )

    with pytest.raises(UnavailableModeError, match="vector store is unavailable") as error:
        registry.check("hybrid")

    assert registry.available() == (BM25, AGENTIC)
    assert (error.value.missing_roles, error.value.vector_store) == ([], False)


async def test_a_hybrid_setting_falls_back_to_bm25_when_sqlite_vec_cannot_load() -> None:
    up = await _build(EMBEDDING, instance=HYBRID, vector_store=True)
    down = await _build(EMBEDDING, instance=HYBRID, vector_store=False)

    assert await _mode_of(up) == (HYBRID, None)
    assert await _mode_of(down) == (BM25, FallbackReason.VECTOR_STORE_UNAVAILABLE)


def test_the_best_mode_says_when_the_vector_store_kept_a_default_hybrid_out() -> None:
    registry = ModeRegistry(
        roles=frozenset({EMBEDDING}),
        pipelines=EVERY_PIPELINE,
        vector_store=False,
        defaults=(HYBRID, BM25),  # as if the eval suite had made hybrid a default
    )

    choice = registry.choose(asked=None, library=None, instance=None)

    assert (choice.mode, choice.fallback_reason) == (BM25, FallbackReason.VECTOR_STORE_UNAVAILABLE)


async def test_without_the_vector_store_bm25_answers_and_no_hybrid_mode_is_offered() -> None:
    world = await _build(EMBEDDING, LLM, vector_store=False)

    assert await _mode_of(world) == (BM25, None)  # BM25 is the only default: nothing was skipped
    shown = await world.module.get_library_retrieval(GetLibraryRetrievalQuery(library=LIB))
    assert shown.available_modes == [BM25, AGENTIC]


async def test_asking_for_hybrid_without_the_vector_store_fails_clearly() -> None:
    world = await _build(EMBEDDING, vector_store=False)

    with pytest.raises(UnavailableModeError, match="extension, sqlite-vec or pgvector, cannot"):
        await _mode_of(world, "hybrid")


def test_hyde_over_budget_falls_back_to_hybrid_although_hybrid_is_no_default() -> None:
    registry = ModeRegistry(roles=frozenset({EMBEDDING, LLM}), pipelines=EVERY_PIPELINE)

    assert registry.best() is BM25
    assert registry.cheaper_than(HYDE) is HYBRID
    assert registry.cheaper_than(AGENTIC) is BM25


# ---------------------------------------------------------------- who may use which mode (#731)

ROLE, GROUP = ModeRuleKind.ROLE, ModeRuleKind.GROUP
EVERY_ROLE = (EMBEDDING, LLM)
ME = "account-1"


def _rule(kind: ModeRuleKind, subject: str, *modes: RetrievalMode) -> ModeRule:
    return ModeRule(kind=kind, subject=subject, modes=frozenset(modes))


def _member(*groups: str, role: AccountRole = AccountRole.USER) -> Searcher:
    return Searcher(role=role, groups=frozenset(groups))


def test_an_account_no_rule_matches_may_use_every_mode() -> None:
    rules = [_rule(GROUP, "contractors", BM25), _rule(ROLE, "admin", BM25, HYBRID)]

    assert allowed_modes(rules, _member("staff")) is None
    assert allowed_modes([], _member("contractors")) is None
    assert allowed_modes(rules, None) is None  # work no person started


def test_an_account_may_use_what_its_role_and_its_groups_allow_together() -> None:
    rules = [
        _rule(ROLE, "user", HYBRID),
        _rule(GROUP, "contractors", BM25),
        _rule(GROUP, "researchers", AGENTIC),
        _rule(GROUP, "others", VECTOR),
    ]

    assert allowed_modes(rules, _member()) == {BM25, HYBRID}
    assert allowed_modes(rules, _member("contractors", "researchers")) == {BM25, HYBRID, AGENTIC}
    # An operator is matched like anyone else: by a rule for `admin` or for one of its groups.
    assert allowed_modes(rules, _member(role=AccountRole.ADMIN)) is None
    assert allowed_modes(rules, _member("contractors", role=AccountRole.ADMIN)) == {BM25}


def test_bm25_is_always_allowed() -> None:
    assert allowed_modes([_rule(GROUP, "g", AGENTIC)], _member("g")) == {BM25, AGENTIC}


@pytest.mark.parametrize(
    ("kind", "subject", "modes"),
    [(ROLE, "owner", [BM25]), (GROUP, "", [BM25]), (GROUP, " staff", [BM25]), (ROLE, "user", [])],
)
def test_a_rule_names_a_role_or_a_group_and_a_mode(
    kind: ModeRuleKind, subject: str, modes: list[RetrievalMode]
) -> None:
    with pytest.raises(InvalidModeRuleError):
        ModeRule(kind=kind, subject=subject, modes=frozenset(modes))


@pytest.mark.parametrize(
    ("asked", "account", "library", "instance", "chosen"),
    [
        ("vector", HYBRID, HYDE, AGENTIC, VECTOR),  # the call
        (None, HYBRID, HYDE, AGENTIC, HYBRID),  # the account's own setting
        (None, None, HYDE, AGENTIC, HYDE),  # the library
        (None, None, None, AGENTIC, AGENTIC),  # the instance
        (None, None, None, None, BM25),  # the best available
    ],
)
def test_the_order_is_the_call_the_account_the_library_the_instance_the_best(
    asked: str | None,
    account: RetrievalMode | None,
    library: RetrievalMode | None,
    instance: RetrievalMode | None,
    chosen: RetrievalMode,
) -> None:
    registry = ModeRegistry(roles=frozenset(EVERY_ROLE), pipelines=EVERY_PIPELINE)

    choice = registry.choose(asked=asked, account=account, library=library, instance=instance)

    assert (choice.mode, choice.fallback_reason) == (chosen, None)


@pytest.mark.parametrize(
    ("allowed", "roles", "chosen", "reason"),
    [
        # The account's own mode is no longer allowed: the library's answers.
        ({BM25, HYDE}, EVERY_ROLE, HYDE, FallbackReason.MODE_NOT_ALLOWED),
        # Neither is the library's: the instance's answers.
        ({BM25, AGENTIC}, EVERY_ROLE, AGENTIC, FallbackReason.MODE_NOT_ALLOWED),
        # None of the three is allowed: the best allowed mode answers.
        ({BM25}, EVERY_ROLE, BM25, FallbackReason.MODE_NOT_ALLOWED),
        # Allowed but its model is gone: the first skipped setting gives the reason.
        (None, (LLM,), AGENTIC, FallbackReason.MODE_UNAVAILABLE),
        ({BM25, HYBRID}, (LLM,), BM25, FallbackReason.MODE_UNAVAILABLE),
    ],
)
def test_every_step_is_limited_to_what_the_account_may_use_and_what_can_run(
    allowed: set[RetrievalMode] | None,
    roles: tuple[ModelRole, ...],
    chosen: RetrievalMode,
    reason: FallbackReason,
) -> None:
    registry = ModeRegistry(
        roles=frozenset(roles),
        pipelines=EVERY_PIPELINE,
        allowed=None if allowed is None else frozenset(allowed),
    )

    choice = registry.choose(asked=None, account=HYBRID, library=HYDE, instance=AGENTIC)

    assert (choice.mode, choice.fallback_reason) == (chosen, reason)


def test_a_call_for_a_mode_the_account_may_not_use_is_refused_with_the_allowed_ones() -> None:
    registry = ModeRegistry(
        roles=frozenset({LLM}), pipelines=EVERY_PIPELINE, allowed=frozenset({BM25, HYBRID})
    )

    with pytest.raises(ModeNotAllowedError) as refused:
        registry.choose(asked="agentic", library=None, instance=None)

    # Only what the account may ask for now: hybrid is allowed, but no embedding model is set.
    assert refused.value.allowed == ["bm25"]
    assert "not allowed for your account; allowed modes: bm25" in str(refused.value)
    with pytest.raises(UnavailableModeError):
        registry.choose(asked="hybrid", library=None, instance=None)


def test_hyde_over_budget_falls_to_hybrid_only_when_the_account_may_use_hybrid() -> None:
    every = ModeRegistry(roles=frozenset(EVERY_ROLE), pipelines=EVERY_PIPELINE)
    limited = replace(every, allowed=frozenset({HYDE}))

    assert every.cheaper_than(HYDE) is HYBRID
    assert limited.cheaper_than(HYDE) is BM25


async def test_a_limited_group_is_refused_another_mode_and_searches_with_bm25() -> None:
    settings = InMemoryModeSettings()
    world = await _build(EMBEDDING, searcher=_member("contractors"), mode_settings=settings)
    await world.module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))
    await world.module.save_mode_rule(
        SaveModeRuleCommand(kind=GROUP, subject="contractors", modes=[BM25])
    )

    with pytest.raises(ModeNotAllowedError) as refused:
        await _mode_of(world, "hybrid")

    assert refused.value.allowed == ["bm25"]
    assert await _mode_of(world) == (BM25, FallbackReason.MODE_NOT_ALLOWED)
    with pytest.raises(ModeNotAllowedError):
        await world.module.search_all_libraries(SearchAllQuery(query="token", mode="hybrid"))


async def test_an_account_outside_the_group_keeps_every_mode() -> None:
    world = await _build(
        EMBEDDING, searcher=_member("staff"), mode_rules=(_rule(GROUP, "contractors", BM25),)
    )

    assert await _mode_of(world, "hybrid") == (HYBRID, None)


async def test_an_accounts_own_mode_answers_its_searches_until_it_clears_it() -> None:
    world = await _build(EMBEDDING, LLM, searcher=_member(), instance=BM25)
    module = world.module

    chosen = await module.set_account_retrieval(
        SetAccountRetrievalCommand(account=ME, mode="Hybrid")
    )

    assert (chosen.mode, chosen.effective_mode, chosen.limited) == (HYBRID, HYBRID, False)
    mine = await module.search_docs(SearchDocsQuery(library=LIB, query="token"), caller=ME)
    theirs = await module.search_docs(SearchDocsQuery(library=LIB, query="token"), caller="other")
    docs = await module.query_docs(QueryDocsQuery(library_id=LIB, query="token"), caller=ME)
    said = mine.retrieval, theirs.retrieval
    assert [(r.mode, r.source) for r in said] == [
        (HYBRID, ModeSource.ACCOUNT),  # the result says the account chose it
        (BM25, ModeSource.INSTANCE),
    ]
    assert docs.retrieval_mode is HYBRID
    # The call still wins over the account's own mode.
    asked = SearchDocsQuery(library=LIB, query="token", mode="agentic")
    called = (await module.search_docs(asked, caller=ME)).retrieval
    assert (called.mode, called.source) == (AGENTIC, ModeSource.CALL)

    cleared = await module.set_account_retrieval(SetAccountRetrievalCommand(account=ME, mode=None))

    assert (cleared.mode, cleared.effective_mode) == (None, BM25)
    again = await module.search_docs(SearchDocsQuery(library=LIB, query="token"), caller=ME)
    assert again.retrieval.mode is BM25


async def test_an_account_cannot_choose_a_mode_it_may_not_use_or_that_cannot_run() -> None:
    world = await _build(
        EMBEDDING, searcher=_member(), mode_rules=(_rule(ROLE, "user", BM25, HYBRID, AGENTIC),)
    )
    module = world.module

    with pytest.raises(ModeNotAllowedError):
        await module.set_account_retrieval(SetAccountRetrievalCommand(account=ME, mode="vector"))
    with pytest.raises(UnavailableModeError):  # allowed, but no LLM is configured
        await module.set_account_retrieval(SetAccountRetrievalCommand(account=ME, mode="agentic"))

    shown = await module.get_account_retrieval(GetAccountRetrievalQuery(account=ME))
    assert shown.limited
    assert [(m.mode, m.available, m.allowed, m.missing_roles) for m in shown.modes] == [
        (BM25, True, True, []),
        (VECTOR, False, False, []),  # no pipeline in this build of the module
        (HYBRID, True, True, []),
        (HYDE, False, False, [LLM]),
        (AGENTIC, False, True, [LLM]),
    ]


async def test_an_own_mode_the_account_may_no_longer_use_falls_back_and_says_why() -> None:
    settings = InMemoryModeSettings()
    world = await _build(EMBEDDING, searcher=_member(), mode_settings=settings)
    await world.module.set_account_retrieval(SetAccountRetrievalCommand(account=ME, mode="hybrid"))

    await world.module.save_mode_rule(SaveModeRuleCommand(kind=ROLE, subject="user", modes=[BM25]))

    found = await world.module.search_docs(SearchDocsQuery(library=LIB, query="token"), caller=ME)
    ran = found.retrieval
    # The account's setting was what the search set out to run, and policy skipped it.
    assert (ran.mode, ran.source, ran.wanted, ran.fallback_reason) == (
        BM25,
        ModeSource.ACCOUNT,
        HYBRID,
        FallbackReason.MODE_NOT_ALLOWED,
    )
    # Across libraries the default was always bm25, so nothing fell back there.
    everywhere = await world.module.search_all_libraries(SearchAllQuery(query="token"), caller=ME)
    assert everywhere.retrieval.mode is BM25


async def test_a_library_mode_the_setter_may_not_use_can_stay_but_not_be_newly_set() -> None:
    settings = InMemoryModeSettings()
    world = await _build(EMBEDDING, LLM, searcher=_member("contractors"), mode_settings=settings)
    module = world.module
    await module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="hybrid"))
    await module.save_mode_rule(
        SaveModeRuleCommand(kind=GROUP, subject="contractors", modes=[BM25])
    )

    kept = await module.set_library_retrieval(
        SetLibraryRetrievalCommand(library=LIB, mode="hybrid", rerank_top_n=5)
    )
    with pytest.raises(ModeNotAllowedError):
        await module.set_library_retrieval(SetLibraryRetrievalCommand(library=LIB, mode="agentic"))

    assert kept.mode is HYBRID
    assert [m.mode for m in kept.modes if m.allowed] == [BM25]
    assert kept.available_modes == [BM25, HYBRID, HYDE, AGENTIC]  # what can run, as before


async def test_a_configured_rule_wins_over_a_stored_one_and_is_read_only() -> None:
    settings = InMemoryModeSettings()
    await settings.save_rule(_rule(ROLE, "user", AGENTIC))
    await settings.save_rule(_rule(GROUP, "staff", HYBRID))
    configured = replace(_rule(ROLE, "user", BM25), configured=True)
    world = await _build(mode_settings=settings, mode_rules=(configured,))
    module = world.module

    listed = await module.list_mode_rules(ListModeRulesQuery())

    assert [(r.kind, r.subject, r.modes, r.configured) for r in listed.rules] == [
        (ROLE, "user", [BM25], True),
        (GROUP, "staff", [HYBRID], False),
    ]
    with pytest.raises(ConfiguredModeRuleError):
        await module.save_mode_rule(SaveModeRuleCommand(kind=ROLE, subject="user", modes=[HYBRID]))
    with pytest.raises(ConfiguredModeRuleError, match="of the role 'user' is set in"):
        await module.remove_mode_rule(RemoveModeRuleCommand(kind=ROLE, subject="user"))


async def test_removing_a_rule_lifts_the_limit_and_an_unknown_one_is_not_found() -> None:
    world = await _build(EMBEDDING, searcher=_member("contractors"))
    module = world.module
    await module.save_mode_rule(
        SaveModeRuleCommand(kind=GROUP, subject="contractors", modes=[BM25])
    )

    await module.remove_mode_rule(RemoveModeRuleCommand(kind=GROUP, subject="contractors"))

    assert await _mode_of(world, "hybrid") == (HYBRID, None)
    with pytest.raises(UnknownModeRuleError, match="stored for the group 'contractors'"):
        await module.remove_mode_rule(RemoveModeRuleCommand(kind=GROUP, subject="contractors"))
    with pytest.raises(InvalidModeRuleError):
        await module.save_mode_rule(SaveModeRuleCommand(kind=ROLE, subject="owner", modes=[BM25]))


@pytest.fixture(params=["memory", *SQL_BACKENDS])
async def mode_settings(request: pytest.FixtureRequest) -> AsyncIterator[ModeSettings]:
    if request.param == "memory":
        yield InMemoryModeSettings()
        return
    if request.param == "postgres":
        request.getfixturevalue("on_postgres")
    container = Container.build(Settings())
    async with container.running(jobs=False):
        yield SqliteModeSettings(engine=container.engine)


async def test_stored_rules_are_replaced_listed_in_order_and_removed(
    mode_settings: ModeSettings,
) -> None:
    await mode_settings.save_rule(_rule(GROUP, "github:acme/docs", BM25))
    await mode_settings.save_rule(_rule(GROUP, "contractors", BM25, HYBRID))
    await mode_settings.save_rule(_rule(ROLE, "user", HYBRID))
    await mode_settings.save_rule(_rule(ROLE, "user", BM25, AGENTIC))

    assert await mode_settings.rules() == [
        _rule(ROLE, "user", BM25, AGENTIC),
        _rule(GROUP, "contractors", BM25, HYBRID),
        _rule(GROUP, "github:acme/docs", BM25),
    ]
    assert await mode_settings.remove_rule(GROUP, "contractors")
    assert not await mode_settings.remove_rule(GROUP, "contractors")
    assert not await mode_settings.remove_rule(ROLE, "contractors")  # the kind is part of the key
    assert len(await mode_settings.rules()) == 2


async def test_an_accounts_own_mode_is_stored_replaced_and_cleared(
    mode_settings: ModeSettings,
) -> None:
    await mode_settings.set_account_mode(ME, HYBRID)
    await mode_settings.set_account_mode(ME, AGENTIC)

    assert await mode_settings.account_mode(ME) is AGENTIC
    assert await mode_settings.account_mode("other") is None

    await mode_settings.set_account_mode(ME, None)

    assert await mode_settings.account_mode(ME) is None


async def test_an_operator_limited_by_a_rule_still_sees_every_mode_to_write_rules_with() -> None:
    limited = _rule(ROLE, "admin", BM25)
    world = await _build(EMBEDDING, searcher=_member(role=AccountRole.ADMIN), mode_rules=(limited,))

    listed = await world.module.list_mode_rules(ListModeRulesQuery())
    own = await world.module.get_account_retrieval(GetAccountRetrievalQuery(account=ME))

    assert all(status.allowed for status in listed.modes)
    assert [status.mode for status in own.modes if status.allowed] == [BM25]


async def test_the_modes_on_offer_are_those_the_caller_may_use() -> None:
    limited = _rule(GROUP, "contractors", BM25, AGENTIC)
    world = await _build(EMBEDDING, searcher=_member("contractors"), mode_rules=(limited,))
    free = await _build(EMBEDDING, searcher=_member("staff"), mode_rules=(limited,))

    # Allowed and able to run: agentic is allowed but has no LLM, hybrid runs but is not allowed.
    assert (await world.module.list_modes()).modes == [BM25]
    assert (await free.module.list_modes()).modes == [BM25, HYBRID]
