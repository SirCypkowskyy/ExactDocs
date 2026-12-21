"""Who may search: REST accepts a session cookie or a bearer token, MCP only a bearer token."""

from collections.abc import AsyncIterator
from typing import Any

import httpx
import httpx2
import pytest
from fastapi import FastAPI
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from pydantic import SecretStr

from app_lifespan import serving
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.dtos import CreateFirstAdminCommand

HORSE = "correct horse battery staple"
SEARCH = "/api/v1/libraries/acme/payments/search"
# The library does not exist, so a caller who got in sees 404 and one who did not sees 401.
ASKING = {"q": "hook"}


@pytest.fixture
def container() -> Container:
    return Container.build(Settings())


@pytest.fixture
async def app(container: Container) -> AsyncIterator[FastAPI]:
    """The app, running: its lifespan runs the container and the MCP session manager.

    The container is not also run on its own: one run at a time (#203).

    Yields:
        The running app, with its first admin.
    """
    async with serving(create_app(container)) as app:
        await container.identity.create_first_admin(
            CreateFirstAdminCommand(username="ada", password=SecretStr(HORSE))
        )
        yield app


@pytest.fixture
async def signed_in(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        login = {"username": "ada", "password": HORSE}
        assert (await client.post("/api/v1/session", json=login)).status_code == 201
        yield client


@pytest.fixture
async def token(signed_in: httpx.AsyncClient) -> str:
    response = await signed_in.post("/api/v1/tokens", json={"name": "agent"})
    return response.json()["token"]


@pytest.fixture
async def anonymous(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        yield client


@pytest.mark.parametrize(
    ("credentials", "status"), [("none", 401), ("cookie", 404), ("bearer", 404)]
)
async def test_rest_search_needs_a_cookie_or_a_bearer(
    anonymous: httpx.AsyncClient,
    signed_in: httpx.AsyncClient,
    token: str,
    credentials: str,
    status: int,
) -> None:
    client, headers = {
        "none": (anonymous, {}),
        "cookie": (signed_in, {}),
        "bearer": (anonymous, {"authorization": f"Bearer {token}"}),
    }[credentials]

    response = await client.get(SEARCH, params=ASKING, headers=headers)

    assert response.status_code == status


def mcp_client(app: FastAPI, token: str | None) -> Client[StreamableHttpTransport]:
    def factory(
        headers: dict[str, str] | None = None,
        timeout: httpx2.Timeout | None = None,
        auth: httpx2.Auth | None = None,
        **extra: Any,
    ) -> httpx2.AsyncClient:
        return httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            headers=headers,
            timeout=timeout,
            auth=auth,
            **extra,
        )

    transport = StreamableHttpTransport(
        "http://localhost/mcp",
        headers={"authorization": f"Bearer {token}"} if token else None,
        httpx_client_factory=factory,
    )
    return Client(transport)


CALL = {"library": "/acme/payments", "query": "hook"}


@pytest.mark.parametrize("credentials", ["none", "bearer"])
async def test_mcp_search_needs_a_bearer(app: FastAPI, token: str, credentials: str) -> None:
    if credentials == "none":
        with pytest.raises(Exception, match="error response"):
            async with mcp_client(app, None) as mcp:
                await mcp.call_tool("search_docs", CALL)
        return
    async with mcp_client(app, token) as mcp:
        result = await mcp.call_tool("search_docs", CALL, raise_on_error=False)
    assert result.is_error
    assert "not_found" in str(result.content)  # past authentication, into the use case


async def test_a_session_cookie_sent_to_mcp_is_refused(
    anonymous: httpx.AsyncClient, signed_in: httpx.AsyncClient
) -> None:
    cookie = {"cookie": f"exactdocs_session={signed_in.cookies['exactdocs_session']}"}
    response = await anonymous.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search_docs", "arguments": CALL},
        },
        headers={"accept": "application/json, text/event-stream", **cookie},
    )

    assert response.status_code == 401


CHUNK = "/api/v1/chunks/" + "f" * 32


@pytest.mark.parametrize(
    ("credentials", "status"), [("none", 401), ("cookie", 404), ("bearer", 404)]
)
async def test_rest_chunk_read_needs_a_cookie_or_a_bearer(
    anonymous: httpx.AsyncClient,
    signed_in: httpx.AsyncClient,
    token: str,
    credentials: str,
    status: int,
) -> None:
    client, headers = {
        "none": (anonymous, {}),
        "cookie": (signed_in, {}),
        "bearer": (anonymous, {"authorization": f"Bearer {token}"}),
    }[credentials]

    response = await client.get(CHUNK, headers=headers)

    assert response.status_code == status  # unknown ID: 404 for a caller who got in


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [("read_chunk", {"chunk_id": "f" * 32}), ("read_article", {"library": "/a/b", "path": "x.md"})],
)
async def test_mcp_reads_need_a_bearer(
    app: FastAPI, token: str, tool: str, arguments: dict[str, str]
) -> None:
    with pytest.raises(Exception, match="error response"):
        async with mcp_client(app, None) as mcp:
            await mcp.call_tool(tool, arguments)
    async with mcp_client(app, token) as mcp:
        result = await mcp.call_tool(tool, arguments, raise_on_error=False)
    assert result.is_error
    assert "not_found" in str(result.content)


@pytest.mark.parametrize(
    ("credentials", "status"), [("none", 401), ("cookie", 404), ("bearer", 404)]
)
async def test_rest_article_read_needs_a_cookie_or_a_bearer(
    anonymous: httpx.AsyncClient,
    signed_in: httpx.AsyncClient,
    token: str,
    credentials: str,
    status: int,
) -> None:
    client, headers = {
        "none": (anonymous, {}),
        "cookie": (signed_in, {}),
        "bearer": (anonymous, {"authorization": f"Bearer {token}"}),
    }[credentials]

    response = await client.get(
        "/api/v1/libraries/acme/payments/article", params={"path": "a.md"}, headers=headers
    )

    assert response.status_code == status


async def test_rest_search_all_needs_a_cookie_or_a_bearer_and_checks_its_input(
    anonymous: httpx.AsyncClient, signed_in: httpx.AsyncClient, token: str
) -> None:
    url = "/api/v1/search"
    assert (await anonymous.get(url, params=ASKING)).status_code == 401

    found = await signed_in.get(url, params=ASKING)
    assert found.status_code == 200
    assert found.json()["results"] == []
    assert found.json()["libraries"] == []
    bearer = {"authorization": f"Bearer {token}"}
    assert (await anonymous.get(url, params=ASKING, headers=bearer)).status_code == 200

    assert (await signed_in.get(url, params={"q": ""})).status_code == 422
    assert (await signed_in.get(url, params={"q": "x", "limit": 51})).status_code == 422
    assert (await signed_in.get(url, params={"q": "x", "library": "react"})).status_code == 422
    assert (await signed_in.get(url, params={"q": "x", "library": "/no/body"})).status_code == 404


async def test_rest_search_all_takes_a_mode_and_several_libraries(
    signed_in: httpx.AsyncClient,
) -> None:
    url = "/api/v1/search"
    many = [f"/a/l{i}" for i in range(51)]

    bm25 = await signed_in.get(url, params={"q": "x", "mode": "bm25"})
    vector = await signed_in.get(url, params={"q": "x", "mode": "vector"})
    several = await signed_in.get(url, params={"q": "x", "library": ["/no/body", "/acme/pay"]})
    too_many = await signed_in.get(url, params={"q": "x", "library": many})

    assert bm25.status_code == 200
    assert (bm25.json()["retrieval"]["mode"], bm25.json()["retrieval"].get("fallback_reason")) == (
        "bm25",
        None,
    )
    assert bm25.json()["libraries_without_vectors"] == []
    # No embedding model here: the vector modes are not available, and the error says why.
    assert vector.status_code == 422
    assert vector.json()["error"] == "mode_unavailable"
    assert "embedding" in vector.json()["detail"]
    assert several.status_code == 404
    assert too_many.status_code == 422
    joined = await signed_in.get(url, params={"q": "x", "library": "/no/body,/acme/pay"})
    assert joined.status_code == 404, "a comma separates libraries, as the web client sends them"


async def test_rest_search_reads_a_mode_in_any_case_and_refuses_an_unknown_one(
    signed_in: httpx.AsyncClient,
) -> None:
    padded = await signed_in.get(SEARCH, params={"q": "x", "mode": " BM25 "})
    unknown = await signed_in.get(SEARCH, params={"q": "x", "mode": "fastest"})

    # The library has no index here, so a mode that is accepted gets as far as that lookup.
    assert padded.json()["error"] == "not_found"
    assert (unknown.status_code, unknown.json()["error"]) == (422, "mode_unavailable")
    assert "bm25" in unknown.json()["detail"]


async def test_a_mode_that_is_no_short_text_keeps_its_validation_errors(
    signed_in: httpx.AsyncClient,
) -> None:
    setting = "/api/v1/libraries/acme/payments/retrieval"
    number = await signed_in.put(setting, json={"mode": 5})
    long_body = await signed_in.put(setting, json={"mode": "x" * 300})
    long_query = await signed_in.get(SEARCH, params={"q": "x", "mode": "x" * 300})
    padded = await signed_in.get(SEARCH, params={"q": "x", "mode": " HYBRID "})

    def fields(response: httpx.Response) -> list[tuple[list[str], str]]:
        return [(field["loc"], field["type"]) for field in response.json()["fields"]]

    assert fields(number) == [(["body", "mode"], "string_type")]
    assert fields(long_body) == [(["body", "mode"], "string_too_long")]
    assert fields(long_query) == [(["query", "mode"], "string_too_long")]
    # A mode that cannot run is named as it was sent.
    assert "retrieval mode ' HYBRID ' is not available" in padded.json()["detail"]


async def test_rest_search_all_reads_a_mode_as_text_whatever_its_schema_lists(
    signed_in: httpx.AsyncClient,
) -> None:
    url = "/api/v1/search"
    padded = await signed_in.get(url, params={"q": "x", "mode": " BM25 "})
    one_version = await signed_in.get(url, params={"q": "x", "mode": "hybrid_hyde"})
    long_query = await signed_in.get(url, params={"q": "x", "mode": "x" * 300})

    assert (padded.status_code, padded.json()["retrieval"]["mode"]) == (200, "bm25")
    # Not in the schema's list, still read by the use case: it names the modes that can run.
    assert (one_version.status_code, one_version.json()["error"]) == (422, "mode_unavailable")
    assert "retrieval mode 'hybrid_hyde' is not available" in one_version.json()["detail"]
    assert [(f["loc"], f["type"]) for f in long_query.json()["fields"]] == [
        (["query", "mode"], "string_too_long")
    ]
