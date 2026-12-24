"""The request ID (#1118): on every answer, in every error, and in the log of an unhandled one."""

import logging
import re
import traceback
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.errors import IndexBackendUnavailableError

HEADER = "X-Request-Id"


@pytest.fixture
async def container() -> AsyncIterator[Container]:
    container = Container.build(Settings())
    yield container
    await container.engine.dispose()


@pytest.fixture
def app(container: Container) -> FastAPI:
    return create_app(container)


def client_of(app: FastAPI, *, cookies: dict[str, str] | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://localhost",
        cookies=cookies,
    )


@pytest.mark.parametrize(
    ("method", "path", "headers", "status"),
    [
        ("GET", "/api/v1/libraries", {}, 200),
        ("GET", "/api/v1/libraries/no/such", {}, 404),
        ("GET", "/api/v1/libraries?limit=0", {}, 422),
        ("DELETE", "/api/v1/libraries", {}, 405),
        ("GET", "/api/nope", {}, 404),
        # Refused by the middleware, before any route.
        ("GET", "/api/v1/libraries", {"host": "evil.example"}, 400),
        ("POST", "/api/v1/libraries", {"origin": "https://evil.example"}, 403),
    ],
)
async def test_every_answer_has_an_id_the_server_made(
    app: FastAPI,
    container: Container,
    demo_catalog: dict[str, str],
    method: str,
    path: str,
    headers: dict[str, str],
    status: int,
) -> None:
    async with container.running(), client_of(app, cookies=demo_catalog) as client:
        first = await client.request(method, path, headers={**headers, HEADER: "sent-by-client"})
        second = await client.request(method, path, headers=headers)

    assert first.status_code == status
    assert len(first.headers.get_list(HEADER)) == 1
    assert re.fullmatch(r"[0-9a-f]{16}", first.headers[HEADER])
    assert first.headers[HEADER] != second.headers[HEADER]
    assert "sent-by-client" not in first.text
    if status >= 400 and first.headers["content-type"] == "application/json":
        assert first.json()["request_id"] == first.headers[HEADER]


async def test_the_setup_guard_answers_with_the_id(app: FastAPI, container: Container) -> None:
    async with container.running(), client_of(app) as client:
        response = await client.get("/api/v1/libraries")

    assert response.json()["error"] == "setup_required"
    assert response.json()["request_id"] == response.headers[HEADER]


@pytest.mark.parametrize("path", ["/api/boom", "/boom"])
async def test_an_unhandled_error_carries_the_id_of_its_answer(app: FastAPI, path: str) -> None:
    raised: list[Exception] = []

    async def boom() -> None:
        error = RuntimeError("internals")
        raised.append(error)
        raise error

    app.add_api_route(path, boom)
    async with client_of(app) as client:
        response = await client.get(path, headers={HEADER: "sent-by-client"})

    logged = "".join(traceback.format_exception(raised[0]))
    assert response.status_code == 500
    assert response.headers.get_list(HEADER) == [response.headers[HEADER]]
    assert f"Request ID: {response.headers[HEADER]}" in logged
    assert "sent-by-client" not in logged + response.text
    assert "internals" not in response.text
    if path.startswith("/api/"):
        assert response.json()["request_id"] == response.headers[HEADER]


async def test_an_error_raised_in_middleware_carries_the_id(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(*_: object) -> bool:
        raise RuntimeError

    monkeypatch.setattr("exactdocs.bootstrap.serving.rest.SetupGuard._refuse", broken)
    async with client_of(app) as client:
        response = await client.get("/api/v1/libraries")

    assert response.status_code == 500
    assert response.json()["request_id"] == response.headers[HEADER]


async def test_a_stream_that_breaks_carries_the_id_of_its_header(app: FastAPI) -> None:
    raised: list[Exception] = []

    async def events() -> AsyncIterator[str]:
        yield "data: 1\n\n"
        error = RuntimeError("mid-stream")
        raised.append(error)
        raise error

    async def stream() -> StreamingResponse:
        return StreamingResponse(events(), media_type="text/event-stream")

    app.add_api_route("/api/stream", stream)
    async with client_of(app) as client:
        response = await client.get("/api/stream")

    assert response.status_code == 200
    assert raised[0].__notes__ == [f"Request ID: {response.headers[HEADER]}"]


async def test_a_handled_server_error_is_logged_with_the_id(
    app: FastAPI, caplog: pytest.LogCaptureFixture
) -> None:
    async def down() -> None:
        backend = "qdrant"
        raise IndexBackendUnavailableError(backend, "refused")

    app.add_api_route("/api/down", down)
    with caplog.at_level(logging.WARNING):
        async with client_of(app) as client:
            response = await client.get("/api/down")

    assert response.status_code == 503
    assert response.json()["request_id"] == response.headers[HEADER]
    assert response.headers[HEADER] in caplog.text
