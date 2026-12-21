"""RET-06 over REST: a library's retrieval mode, the search `mode`, and the instance setting."""

from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from pydantic import SecretStr
from pydantic import ValidationError as SettingsError

from app_lifespan import serving
from exactdocs.bootstrap.ai.stand_ins import RetrievalStandIns
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import AiSettings, Settings
from exactdocs.catalog.adapters.driven.sqlite import SqliteLibraryRepository
from exactdocs.catalog.models import HostKind, Library, LibraryId, VersionRef
from exactdocs.identity.dtos import CreateFirstAdminCommand
from exactdocs.retrieval.adapters.driven.static_model_roles import StaticModelRoles
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import PipelineAnswer, PipelineRequest, RetrievalMode

HORSE = "correct horse battery staple"
SETTING = "/api/v1/libraries/acme/payments/retrieval"

NO_BUDGETS = {"daily_usd": None, "monthly_usd": None, "daily_tokens": None, "monthly_tokens": None}


class NothingFound:
    """A stand-in hybrid pipeline: these tests are about which mode answers."""

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        del request
        return PipelineAnswer(
            mode=RetrievalMode.HYBRID, hits=(), candidates=0, reranked=0, complete=True
        )


async def _add_payments(container: Container) -> None:
    await SqliteLibraryRepository(engine=container.engine).save(
        Library(
            id=LibraryId("/acme/payments"),
            title="Payments",
            source_url="https://github.com/acme/payments",
            host=HostKind.GITHUB,
            default_branch=VersionRef("main"),
        )
    )


@asynccontextmanager
async def _client(container: Container) -> AsyncGenerator[httpx.AsyncClient]:
    async with serving(create_app(container)) as app:
        await container.identity.create_first_admin(
            CreateFirstAdminCommand(username="ada", password=SecretStr(HORSE))
        )
        await _add_payments(container)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            login = {"username": "ada", "password": HORSE}
            assert (await client.post("/api/v1/session", json=login)).status_code == 201
            yield client


@pytest.fixture
async def plain() -> AsyncIterator[httpx.AsyncClient]:
    async with _client(Container.build(Settings())) as client:
        yield client


@pytest.fixture
def embedding_container() -> Container:
    return Container.build(
        Settings(ai=AiSettings(mode=RetrievalMode.BM25)),
        retrieval=RetrievalStandIns(
            model_roles=StaticModelRoles(roles=frozenset({ModelRole.EMBEDDING})),
            pipelines={RetrievalMode.HYBRID: NothingFound()},
        ),
    )


@pytest.fixture
async def with_embeddings() -> AsyncIterator[httpx.AsyncClient]:
    container = Container.build(
        Settings(ai=AiSettings(mode=RetrievalMode.BM25)),
        retrieval=RetrievalStandIns(
            model_roles=StaticModelRoles(roles=frozenset({ModelRole.EMBEDDING})),
            pipelines={RetrievalMode.HYBRID: NothingFound()},
        ),
    )
    async with _client(container) as client:
        yield client


def _status(mode: str, *missing: str, available: bool = False) -> dict[str, object]:
    """One mode as a mode setting shows it to an account that no mode rule limits."""
    return {
        "mode": mode,
        "available": available,
        "allowed": True,
        "missing_roles": list(missing),
        "vector_store": True,
    }


async def test_a_library_without_a_setting_uses_the_best_mode(plain: httpx.AsyncClient) -> None:
    response = await plain.get(SETTING)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "library": "/acme/payments",
        "mode": None,
        "instance_mode": None,
        "effective_mode": "bm25",
        "fallback_reason": None,
        "available_modes": ["bm25"],
        "modes": [
            _status("bm25", available=True),
            _status("vector", "embedding"),
            _status("hybrid", "embedding"),
            _status("hybrid_hyde", "embedding", "llm"),
            _status("agentic", "llm"),
        ],
        "configured_roles": [],
        "ai_enabled": True,
        "llm": None,
        "judge": None,
        "llm_thinking": None,
        "judge_thinking": None,
        "reranker": None,
        "rerank_top_n": None,
        "effective_rerank_top_n": 32,
        "rerank_with": None,
        "instance_rerank_with": "cross_encoder",
        "effective_reranker": None,
        "budgets": NO_BUDGETS,
        "budget_ceilings": NO_BUDGETS,
        "repo_guidance": "off",
    }


async def test_a_library_turns_repo_guidance_on_and_marks_itself_trusted(
    plain: httpx.AsyncClient,
) -> None:
    notes = await plain.put(SETTING, json={"repo_guidance": "notes"})
    stored_notes = (await plain.get(SETTING)).json()["repo_guidance"]
    trusted = await plain.put(SETTING, json={"repo_guidance": "trusted"})
    unknown = await plain.put(SETTING, json={"repo_guidance": "system"})
    stored_trusted = (await plain.get(SETTING)).json()["repo_guidance"]
    off = await plain.put(SETTING, json={})

    assert notes.status_code == 200, notes.text
    assert (notes.json()["repo_guidance"], stored_notes) == ("notes", "notes")
    assert (trusted.json()["repo_guidance"], stored_trusted) == ("trusted", "trusted")
    assert unknown.status_code == 422, unknown.text
    assert off.json()["repo_guidance"] == "off"
    assert (await plain.get(SETTING)).json()["repo_guidance"] == "off"


async def test_a_library_sets_its_own_rerank_top_n_within_bounds(
    plain: httpx.AsyncClient,
) -> None:
    stored = await plain.put(SETTING, json={"rerank_top_n": 8})
    too_many = await plain.put(SETTING, json={"rerank_top_n": 201})
    none = await plain.put(SETTING, json={"rerank_top_n": 0})

    assert stored.status_code == 200, stored.text
    assert (stored.json()["rerank_top_n"], stored.json()["effective_rerank_top_n"]) == (8, 8)
    assert (too_many.status_code, none.status_code) == (422, 422)
    assert (await plain.get(SETTING)).json()["rerank_top_n"] == 8


async def test_setting_a_mode_whose_model_is_not_configured_is_refused(
    plain: httpx.AsyncClient,
) -> None:
    response = await plain.put(SETTING, json={"mode": "hybrid"})

    assert response.status_code == 422, response.text
    assert response.json()["error"] == "mode_unavailable"
    assert "embedding" in response.json()["detail"]
    assert (await plain.get(SETTING)).json()["mode"] is None


async def test_a_library_that_does_not_exist_has_no_setting(plain: httpx.AsyncClient) -> None:
    response = await plain.put("/api/v1/libraries/acme/nothing/retrieval", json={"mode": "bm25"})

    assert response.status_code == 404, response.text
    assert response.json()["error"] == "not_found"


async def test_searching_with_an_unavailable_mode_names_the_missing_role(
    plain: httpx.AsyncClient,
) -> None:
    response = await plain.get(
        "/api/v1/libraries/acme/payments/search", params={"q": "token", "mode": "hybrid"}
    )

    assert response.status_code == 422, response.text
    body = response.json()
    assert body["error"] == "mode_unavailable"
    assert "needs the embedding role" in body["detail"]


async def test_a_stored_mode_is_kept_and_shown_with_the_instance_mode(
    with_embeddings: httpx.AsyncClient,
) -> None:
    response = await with_embeddings.put(SETTING, json={"mode": "hybrid"})

    assert response.status_code == 200, response.text
    shown = (await with_embeddings.get(SETTING)).json()
    assert (shown["mode"], shown["instance_mode"], shown["effective_mode"]) == (
        "hybrid",
        "bm25",
        "hybrid",
    )
    assert shown["available_modes"] == ["bm25", "vector", "hybrid"]

    cleared = await with_embeddings.put(SETTING, json={"mode": None})
    assert (cleared.json()["mode"], cleared.json()["effective_mode"]) == (None, "bm25")


@pytest.mark.parametrize(
    ("raw", "mode"), [("hybrid", "hybrid"), (" Agentic ", "agentic"), ("", None), ("AUTO", None)]
)
def test_the_instance_mode_is_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, raw: str, mode: str | None
) -> None:
    monkeypatch.setenv("EXACTDOCS_AI__MODE", raw)

    assert Settings().ai.mode == mode


def test_an_unknown_instance_mode_is_refused_at_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXACTDOCS_AI__MODE", "semantic")

    with pytest.raises(SettingsError, match=r"ai\.mode"):
        Settings()


async def test_a_removed_library_added_again_starts_without_its_old_mode(
    embedding_container: Container,
) -> None:
    async with _client(embedding_container) as client:
        assert (await client.put(SETTING, json={"mode": "hybrid"})).status_code == 200

        removed = await client.delete("/api/v1/libraries/acme/payments")
        assert removed.status_code == 200, removed.text
        assert (await client.get(SETTING)).status_code == 404
        await _add_payments(embedding_container)

        shown = (await client.get(SETTING)).json()
        assert (shown["mode"], shown["effective_mode"]) == (None, "bm25")


# ---------------------------------------------------------------- who may use which mode (#731)

RULES = "/api/v1/ai/mode-rules"
OWN = "/api/v1/account/retrieval"


async def test_an_operator_sets_lists_and_removes_mode_rules(plain: httpx.AsyncClient) -> None:
    group = {"kind": "group", "subject": "github:acme/docs", "modes": ["hybrid", "bm25"]}

    saved = await plain.put(RULES, json=group)
    await plain.put(RULES, json={"kind": "role", "subject": "user", "modes": ["bm25"]})
    listed = await plain.get(RULES)
    unknown_role = await plain.put(
        RULES, json={"kind": "role", "subject": "owner", "modes": ["bm25"]}
    )
    no_mode = await plain.put(RULES, json={"kind": "role", "subject": "user", "modes": []})
    # A group's name may hold a slash, so the rule to remove is named in the query.
    removed = await plain.delete(RULES, params={"kind": "group", "subject": "github:acme/docs"})
    again = await plain.delete(RULES, params={"kind": "group", "subject": "github:acme/docs"})

    assert saved.status_code == 200, saved.text
    assert saved.json() == {**group, "modes": ["bm25", "hybrid"], "configured": False}
    assert [(r["kind"], r["subject"], r["modes"]) for r in listed.json()["rules"]] == [
        ("role", "user", ["bm25"]),
        ("group", "github:acme/docs", ["bm25", "hybrid"]),
    ]
    assert (unknown_role.status_code, unknown_role.json()["error"]) == (422, "invalid_mode_rule")
    assert no_mode.status_code == 422, no_mode.text
    assert removed.status_code == 204, removed.text
    assert (again.status_code, again.json()["error"]) == (404, "unknown_mode_rule")


async def test_mode_rules_are_an_operators_and_an_accounts_own_mode_its_own(
    plain: httpx.AsyncClient,
) -> None:
    created = await plain.post("/api/v1/users", json={"username": "bob", "password": HORSE})
    assert created.status_code == 201, created.text
    # Signing in again on the same client replaces the operator's session with bob's.
    login = {"username": "bob", "password": HORSE}
    assert (await plain.post("/api/v1/session", json=login)).status_code == 201

    rules = await plain.get(RULES)
    change = await plain.put(RULES, json={"kind": "role", "subject": "user", "modes": ["bm25"]})
    own = await plain.get(OWN)
    no_model = await plain.put(OWN, json={"mode": "hybrid"})
    cleared = await plain.put(OWN, json={"mode": None})

    assert (rules.status_code, change.status_code) == (403, 403)
    assert own.status_code == 200, own.text
    assert (own.json()["mode"], own.json()["limited"]) == (None, False)
    assert {m["mode"]: m["missing_roles"] for m in own.json()["modes"]} == {
        "bm25": [],
        "vector": ["embedding"],
        "hybrid": ["embedding"],
        "hybrid_hyde": ["embedding", "llm"],
        "agentic": ["llm"],
    }
    assert (no_model.status_code, no_model.json()["error"]) == (422, "mode_unavailable")
    assert cleared.status_code == 200, cleared.text


def test_mode_rules_are_read_from_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXACTDOCS_AI__MODE_RULES__ROLES", '{"user": ["bm25", "hybrid"]}')
    monkeypatch.setenv("EXACTDOCS_AI__MODE_RULES__GROUPS", '{"Corp:Contractors": ["bm25"]}')

    rules = Settings().ai.mode_rules.rules()

    assert [(r.kind.value, r.subject, sorted(r.modes), r.configured) for r in rules] == [
        ("role", "user", ["bm25", "hybrid"], True),
        ("group", "Corp:Contractors", ["bm25"], True),
    ]


@pytest.mark.parametrize("roles", ['{"owner": ["bm25"]}', '{"user": []}', '{"user": ["semantic"]}'])
def test_a_mode_rule_that_could_match_nobody_is_refused_at_start(
    monkeypatch: pytest.MonkeyPatch, roles: str
) -> None:
    monkeypatch.setenv("EXACTDOCS_AI__MODE_RULES__ROLES", roles)

    with pytest.raises(SettingsError, match=r"ai\.mode_rules"):
        Settings()
