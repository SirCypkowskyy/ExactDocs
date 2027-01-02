"""Connecting a GitHub App in the web UI: an existing one, or one GitHub creates from a manifest."""

import asyncio
import logging
import re
from collections.abc import AsyncGenerator, AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from pydantic import SecretStr

from exactdocs.bootstrap._wire.git._github_app import wire_github_app
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.settings._github_app import GitHubAppSettings
from exactdocs.bootstrap.storage.database import migrate, open_database
from exactdocs.identity.constants import SESSION_COOKIE
from exactdocs.ingestion.models import GitHubAppRegistration, RepositoryUrl
from fake_github_app import APP_NAME, APP_OWNER, CLIENT_ID, FakeGitHubApp, fake_github_app
from fixture_repo import DocsRepo

APPS = "/api/v1/github-apps"
APP = f"{APPS}/{CLIENT_ID}"
SETUPS = f"{APPS}/setups"
RETURN = "http://localhost:3000/github-app"
PHRASE = "a long enough passphrase"


@pytest.fixture
def github(docs_repo: DocsRepo, tmp_path: Path) -> Iterator[FakeGitHubApp]:
    with fake_github_app(docs_repo.path, tmp_path / "github") as server:
        yield server


@asynccontextmanager
async def _serving(
    settings: Settings, *, jobs: bool = True, **options: Any
) -> AsyncGenerator[httpx.AsyncClient]:
    """Serve the instance; a second server beside the first runs no jobs (one worker a process)."""
    container = Container.build(settings)
    async with (
        container.running(jobs=jobs),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://localhost",
            **options,
        ) as client,
    ):
        yield client


@pytest.fixture
async def client(demo_catalog: dict[str, str]) -> AsyncIterator[httpx.AsyncClient]:
    async with _serving(Settings(), cookies=demo_catalog) as found:
        yield found


def _details(github: FakeGitHubApp, **changed: str) -> dict[str, str]:
    return {
        "client_id": CLIENT_ID,
        "private_key": github.pem,
        "base_url": github.url,
    } | changed


async def _connect(client: httpx.AsyncClient, github: FakeGitHubApp) -> None:
    connected = await client.put(APPS, json=_details(github))
    assert connected.status_code == 200, connected.text


async def _start(client: httpx.AsyncClient, github: FakeGitHubApp, **more: Any) -> dict[str, Any]:
    body = {"return_url": RETURN, "base_url": github.url, **more}
    started = await client.post(SETUPS, json=body)
    assert started.status_code == 201, started.text
    return started.json()


def _confirm(github: FakeGitHubApp, action: str) -> dict[str, str]:
    """Press GitHub's button; what the browser comes back with."""
    state = parse_qs(urlsplit(action).query)["state"][0]
    back = github.create(f'{{"redirect_url": "{RETURN}"}}', state)
    return {name: values[0] for name, values in parse_qs(urlsplit(back).query).items()}


async def _check(client: httpx.AsyncClient, github: FakeGitHubApp) -> tuple[int, str | None]:
    body = {"url": github.clone_url("acme/docs"), "credential": {"kind": "github_app"}}
    answer = await client.post("/api/v1/repositories/check", json=body)
    return answer.status_code, answer.json().get("error")


def _shown(github: FakeGitHubApp, **changed: object) -> dict[str, object]:
    """The answer about the instance's apps, when this is the only one."""
    return {"apps": [_app(github, **changed)]}


def _app(github: FakeGitHubApp, **changed: object) -> dict[str, object]:
    return {
        "base_url": github.url,
        "origin": "web_ui",
        "client_id": CLIENT_ID,
        "name": APP_NAME,
        "page": github.page,
        "owner": APP_OWNER,
        "organization": True,
        "unreadable": False,
        "libraries": 0,
    } | changed


# ----------------------------------------------------------------- an app that exists


async def test_a_connected_app_counts_at_once_and_after_a_restart(
    client: httpx.AsyncClient, demo_catalog: dict[str, str], github: FakeGitHubApp
) -> None:
    assert await _check(client, github) == (422, "github_app_not_configured")

    connected = await client.put(APPS, json=_details(github))

    assert (connected.status_code, connected.json()) == (200, _shown(github))
    assert (await client.get(APPS)).json() == _shown(github)
    assert await _check(client, github) == (200, None)
    async with _serving(Settings(), jobs=False, cookies=demo_catalog) as another_process:
        assert await _check(another_process, github) == (200, None)
        assert (await another_process.delete(APP)).status_code == 204
    # Removed through the other process: this one keeps neither the key nor a token.
    assert await _check(client, github) == (422, "github_app_not_configured")


@pytest.mark.parametrize(
    ("changed", "error"),
    [
        ({"client_id": "Iv23another"}, "github_app_refused"),
        ({"private_key": "not a key"}, "invalid_github_app"),
        ({"base_url": "http://github.example.test"}, "invalid_github_app"),
        ({"base_url": "http://127.0.0.1:9"}, "github_unavailable"),
    ],
)
async def test_details_github_does_not_accept_change_nothing(
    client: httpx.AsyncClient, github: FakeGitHubApp, changed: dict[str, str], error: str
) -> None:
    await _connect(client, github)

    refused = await client.put(APPS, json=_details(github, **changed))

    assert (refused.status_code, refused.json()["error"]) == (422, error)
    assert not any(value in refused.text for value in changed.values())
    assert (await client.get(APPS)).json() == _shown(github)


async def test_an_address_where_no_github_answers_is_named(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    github.next.append((404, {}, {"message": "Not Found"}))
    missing = await client.put(APPS, json=_details(github))
    github.next.append((200, {}, {"html_url": "https://elsewhere.example/apps/x"}))
    other = await client.put(APPS, json=_details(github))

    for refused in (missing, other):
        assert (refused.status_code, refused.json()["error"]) == (422, "invalid_github_app")
        assert "no GitHub API answers" in refused.json()["message"]


async def test_the_key_is_nowhere_in_the_open(
    client: httpx.AsyncClient,
    github: FakeGitHubApp,
    isolated_data_dir: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    connected = await client.put(APPS, json=_details(github))
    answer = _confirm(github, (await _start(client, github))["action"])
    created = await client.post(f"{SETUPS}/finish", json=answer)
    assert created.status_code == 200, created.text
    invalid = await client.put(APPS, json={"private_key": github.pem})
    assert invalid.status_code == 422

    texts = [connected.text, created.text, invalid.text, caplog.text, (await client.get(APPS)).text]
    texts += [str(record.__dict__) for record in caplog.records]
    for hidden in (github.pem.splitlines()[5], "client-s3cret", "webhook-s3cret"):
        assert not any(hidden in text for text in texts)
        for file in isolated_data_dir.rglob("*"):  # ruff: ignore[blocking-path-call-in-async-function]
            assert not file.is_file() or hidden.encode() not in file.read_bytes(), file


# ----------------------------------------------------------------- an app GitHub creates


async def test_an_app_is_created_on_github_and_connected(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    started = await _start(client, github)

    assert started["action"].startswith(f"{github.url}/settings/apps/new?state=")
    manifest = started["manifest"]
    assert manifest.pop("name").startswith("ExactDocs ")
    assert manifest.pop("description")
    assert manifest == {
        "url": "https://github.com/SirCypkowskyy/ExactDocs",
        "redirect_url": RETURN,
        "public": False,
        "default_permissions": {"contents": "read"},
        "default_events": [],
    }
    answer = _confirm(github, started["action"])
    finished = await client.post(f"{SETUPS}/finish", json=answer)
    assert (finished.status_code, finished.json()) == (200, _shown(github))
    assert await _check(client, github) == (200, None)

    again = await client.post(f"{SETUPS}/finish", json=answer)
    assert (again.status_code, again.json()["error"]) == (422, "github_app_setup_failed")


async def test_an_organization_can_own_the_app(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    started = await _start(client, github, account="acme-inc")

    assert started["action"].startswith(f"{github.url}/organizations/acme-inc/settings/apps/new?")
    for wrong in ("acme/../x", "-acme", "a" * 40, "acme inc"):
        body = {"return_url": RETURN, "account": wrong}
        assert (await client.post(SETUPS, json=body)).status_code == 422


async def test_the_app_is_named_after_its_account_unless_that_name_is_taken(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    async def proposed(**more: object) -> str:
        return (await _start(client, github, **more))["manifest"]["name"]

    assert await proposed(account="Umbrella") == "ExactDocs Umbrella"
    assert github.calls == []  # nothing says yet that this address is a GitHub

    await _connect(client, github)
    assert await proposed(account="Umbrella") == "ExactDocs Umbrella"
    github.taken |= {"exactdocs-umbrella", f"exactdocs-{'a' * 24}"}
    assert re.fullmatch(r"ExactDocs Umbrella [0-9a-f]{6}", await proposed(account="Umbrella"))

    # GitHub takes 34 characters.
    assert await proposed(account="b" * 39) == f"ExactDocs {'b' * 24}"
    assert re.fullmatch(r"ExactDocs a{17} [0-9a-f]{6}", await proposed(account="a" * 39))
    assert re.fullmatch(r"ExactDocs [0-9a-f]{6}", await proposed())


async def test_a_persons_app_is_created_in_their_own_account(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    github.people.add("ann")
    own = f"{github.url}/settings/apps/new?"
    said = await _start(client, github, account="ann", organization=False)
    assert said["action"].startswith(own)

    await _connect(client, github)
    github.calls.clear()
    asked = await _start(client, github, account="ann")
    assert asked["action"].startswith(own)
    assert github.calls == ["GET /users/ann", "HEAD /apps/exactdocs-ann"]


@pytest.mark.parametrize(
    "url", ["javascript:alert(1)", "/github-app", f"{RETURN}?code=1", "http://u@localhost/x"]
)
async def test_github_only_sends_the_browser_back_to_a_web_address(
    client: httpx.AsyncClient, url: str
) -> None:
    refused = await client.post(SETUPS, json={"return_url": url})

    assert (refused.status_code, refused.json()["error"]) == (422, "invalid_github_app")


async def test_an_answer_that_session_did_not_ask_for_saves_nothing(
    client: httpx.AsyncClient, demo_catalog: dict[str, str], github: FakeGitHubApp
) -> None:
    del demo_catalog
    github.codes.add("planted")
    planted = await client.post(f"{SETUPS}/finish", json={"code": "planted", "state": "guessed"})
    answer = _confirm(github, (await _start(client, github))["action"])
    await client.post(
        "/api/v1/users", json={"username": "ann", "password": PHRASE, "role": "admin"}
    )
    transport = client._transport  # ruff: ignore[private-member-access]
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as another:
        signed_in = await another.post(
            "/api/v1/session", json={"username": "ann", "password": PHRASE}
        )
        assert signed_in.is_success, signed_in.text
        stolen = await another.post(f"{SETUPS}/finish", json=answer)

    for refused in (planted, stolen):
        assert (refused.status_code, refused.json()["error"]) == (422, "github_app_setup_failed")
    assert (await client.get(APPS)).json() == {"apps": []}
    assert "planted" in github.codes  # no code was even sent to GitHub


async def test_a_code_github_does_not_know_fails(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    answer = _confirm(github, (await _start(client, github))["action"])
    github.codes.clear()

    failed = await client.post(f"{SETUPS}/finish", json=answer)

    assert (failed.status_code, failed.json()["error"]) == (422, "github_app_setup_failed")


# ----------------------------------------------------------------- who, and what wins


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", APPS, None),
        ("PUT", APPS, {"client_id": "x", "private_key": "x"}),
        ("DELETE", APP, None),
        ("POST", SETUPS, {"return_url": RETURN}),
        ("POST", f"{SETUPS}/finish", {"code": "x", "state": "x"}),
    ],
)
async def test_only_an_admins_session_may_see_or_change_the_app(
    client: httpx.AsyncClient, method: str, path: str, body: object
) -> None:
    transport = client._transport  # ruff: ignore[private-member-access]
    token = (await client.post("/api/v1/tokens", json={"name": "ci"})).json()["token"]
    await client.post("/api/v1/users", json={"username": "bob", "password": PHRASE})
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as other:
        nobody = await other.request(method, path, json=body)
        headers = {"Authorization": f"Bearer {token}"}
        by_token = await other.request(method, path, json=body, headers=headers)
        await other.post("/api/v1/session", json={"username": "bob", "password": PHRASE})
        assert SESSION_COOKIE in other.cookies
        member = await other.request(method, path, json=body)

    assert (nobody.status_code, by_token.status_code, member.status_code) == (401, 401, 403)


async def test_the_app_of_the_configuration_is_read_only_beside_the_others(
    client: httpx.AsyncClient, demo_catalog: dict[str, str], github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    other = github.add_app("umbrella")
    configured = Settings(github_app=GitHubAppSettings(**github.settings()))
    async with _serving(configured, jobs=False, cookies=demo_catalog) as serving:
        refused = [
            await serving.put(APPS, json=_details(github)),
            await serving.delete(APP),
        ]
        shown = (await serving.get(APPS)).json()
        added = await serving.put(APPS, json=_details(github, client_id=other))

    unknown = dict.fromkeys(("name", "page", "owner", "organization"))
    own = _app(github, origin="configuration", **unknown)
    assert shown == {"apps": [own]}
    for answer in refused:
        assert (answer.status_code, answer.json()["error"]) == (409, "github_app_read_only")
    assert [app["client_id"] for app in added.json()["apps"]] == [CLIENT_ID, other]
    stored = (await client.get(APPS)).json()["apps"]
    assert stored[0] == _app(github)  # still stored, for later
    assert [app["owner"] for app in stored] == [APP_OWNER, "umbrella"]


async def test_libraries_are_counted_and_stop_until_an_app_is_back(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    body = {
        "url": github.clone_url("acme/docs"),
        "ref": "next",
        "include_paths": ["docs/"],
        "credential": {"kind": "github_app"},
    }
    assert (await client.post("/api/v1/libraries", json=body)).status_code == 201
    assert (await client.get(APPS)).json() == _shown(github, libraries=1)

    await client.delete(APP)
    assert (await client.get(APPS)).json() == {"apps": []}
    versions = "/api/v1/libraries/acme/docs/versions"
    stopped = await client.post(versions, json={"ref": "v1.4.0"})
    assert (stopped.status_code, stopped.json()["error"]) == (422, "github_app_not_configured")

    # An app of another account does not read it, so it does not count for that one.
    stranger = github.add_app("umbrella")
    connected = await client.put(APPS, json=_details(github, client_id=stranger))
    assert connected.json()["apps"][0]["libraries"] == 0

    # Another app has another installation; the library's stored one no longer exists.
    other = github.add_app("ACME")
    github.repositories["acme/docs"].app = other
    github.repositories["acme/docs"].installation = 8
    connected = await client.put(APPS, json=_details(github, client_id=other))
    assert [app["libraries"] for app in connected.json()["apps"]] == [0, 1]
    assert (await client.post(versions, json={"ref": "v1.4.0"})).status_code in {201, 202}


async def test_an_app_on_another_github_never_reads_by_the_old_ids(
    client: httpx.AsyncClient, github: FakeGitHubApp, tmp_path: Path, docs_repo: DocsRepo
) -> None:
    await _connect(client, github)
    body = {
        "url": github.clone_url("acme/docs"),
        "ref": "next",
        "include_paths": ["docs/"],
        "credential": {"kind": "github_app"},
    }
    assert (await client.post("/api/v1/libraries", json=body)).status_code == 201
    with fake_github_app(docs_repo.path, tmp_path / "other") as other:  # the same numeric IDs
        await _connect(client, other)
        refused = await client.post("/api/v1/libraries/acme/docs/versions", json={"ref": "v1.4.0"})

        assert (refused.status_code, refused.json()["error"]) == (422, "github_app_no_access")
        assert other.issued == []
        assert other.git_seen == []


async def test_a_token_goes_to_no_other_github_when_its_app_is_removed_during_a_read(
    github: FakeGitHubApp, tmp_path: Path, docs_repo: DocsRepo
) -> None:
    engine = open_database(Settings())
    await migrate(engine)
    wired = wire_github_app(Settings(), engine)
    url = RepositoryUrl.parse(github.clone_url("acme/docs"))
    with fake_github_app(docs_repo.path, tmp_path / "other") as other:
        other_id = other.add_app("other")
        for server, client_id in ((other, other_id), (github, CLIENT_ID)):
            await wired.store.save(
                GitHubAppRegistration(
                    base_url=server.url,
                    client_id=client_id,
                    private_key=server.pem,
                    name=APP_NAME,
                    page=server.page,
                )
            )
        access = await wired.app.connect(url)
        issued = await wired.app.issue(url, access)
        assert await wired.app.confirm(issued, access)

        await wired.store.delete(CLIENT_ID)
        other.calls.clear()

        assert not await wired.app.confirm(issued, access)
        assert other.calls == []
    await wired.client.aclose()
    await engine.dispose()


async def test_after_the_secret_key_changed_the_app_is_connected_again(
    demo_catalog: dict[str, str], github: FakeGitHubApp
) -> None:
    def keyed(letter: str) -> Settings:
        return Settings(secret_key=SecretStr(letter * 40))

    async with _serving(keyed("a"), cookies=demo_catalog) as client:
        await _connect(client, github)
    async with _serving(keyed("b"), cookies=demo_catalog) as client:
        (shown,) = (await client.get(APPS)).json()["apps"]
        assert (shown["origin"], shown["base_url"], shown["unreadable"]) == ("web_ui", None, True)
        assert shown["client_id"] == CLIENT_ID
        assert await _check(client, github) == (422, "github_app_unreadable")
        place = await _place(client, github, "acme/docs")
        assert (place["app"], place["lost"], place["lost_because"]) == (None, None, "unreadable")
        await _connect(client, github)
        assert await _check(client, github) == (200, None)


# ----------------------------------------------------------------- an app for each account


async def _place(client: httpx.AsyncClient, github: FakeGitHubApp, name: str) -> dict[str, Any]:
    return await _place_at(client, github.clone_url(name))


async def _place_at(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
    answer = await client.post(f"{APPS}/installation", json={"url": url})
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _add(
    client: httpx.AsyncClient, github: FakeGitHubApp, name: str, **more: str
) -> httpx.Response:
    body = {
        "url": github.clone_url(name),
        "ref": "next",
        "include_paths": ["docs/"],
        "credential": {"kind": "github_app"},
        **more,
    }
    return await client.post("/api/v1/libraries", json=body)


async def _finished(client: httpx.AsyncClient, job_id: str) -> str:
    for _ in range(1500):
        state = (await client.get(f"/api/v1/jobs/{job_id}")).json()["state"]
        if state in {"succeeded", "failed"}:
            return state
        await asyncio.sleep(0.02)
    raise AssertionError


async def test_every_repository_is_read_with_the_app_of_its_owner(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    needs_one = {
        "installed": False,
        "suspended": False,
        "app": None,
        "page": None,
        "lost": None,
        "lost_because": None,
        "organization": True,
    }
    assert await _place(client, github, "Umbrella/docs") == needs_one
    github.people.add("ann")
    assert await _place(client, github, "ann/notes") == {**needs_one, "organization": False}
    over_ssh = f"ssh://git@{urlsplit(github.url).hostname}:2222/umbrella/docs"
    assert await _place_at(client, over_ssh) == needs_one

    started = await _start(client, github, account="umbrella")
    state = parse_qs(urlsplit(started["action"]).query)["state"][0]
    back = github.create(f'{{"redirect_url": "{RETURN}"}}', state, "umbrella")
    answer = {name: found[0] for name, found in parse_qs(urlsplit(back).query).items()}
    created = (await client.post(f"{SETUPS}/finish", json=answer)).json()["apps"]
    assert [app["owner"] for app in created] == [APP_OWNER, "umbrella"]
    other = created[1]["client_id"]

    page = f"{github.url}/apps/umbrella-reader/installations/new"
    placed = {**needs_one, "app": "umbrella reader", "page": page, "organization": None}
    assert await _place(client, github, "Umbrella/docs") == placed
    github.install("umbrella/docs", installation=9, app=other)
    assert await _place(client, github, "Umbrella/docs") == {**placed, "installed": True}

    for name in ("acme/docs", "umbrella/docs"):
        added = await _add(client, github, name)
        assert added.status_code == 201, added.text
        assert await _finished(client, added.json()["job_id"]) == "succeeded"
    counts = {app["client_id"]: app["libraries"] for app in (await client.get(APPS)).json()["apps"]}
    assert counts == {CLIENT_ID: 1, other: 1}

    # Without the first account's app, the other's libraries go on.
    assert (await client.delete(APP)).status_code == 204
    names = ("acme/docs", "umbrella/docs")
    synced = [await client.post(f"/api/v1/libraries/{name}/sync") for name in names]
    assert [answer.is_success for answer in synced] == [False, True]
    assert synced[0].json()["error"] == "github_app_no_access"


async def _in_state(client: httpx.AsyncClient, state: str) -> list[str]:
    answer = await client.get("/api/v1/libraries", params={"sync_state": state})
    assert answer.status_code == 200, answer.text
    return [library["id"] for library in answer.json()["libraries"]]


async def test_a_library_without_its_app_has_no_access_until_one_is_connected(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    added = await _add(client, github, "acme/docs")
    assert await _finished(client, added.json()["job_id"]) == "succeeded"

    async def no_access() -> list[str]:
        return (await client.get("/api/v1/jobs/latest")).json()["no_access"]

    assert await no_access() == []
    assert await _in_state(client, "no_access") == []
    assert await _in_state(client, "succeeded") == ["/acme/docs"]

    # An app of another account does not take over.
    other = github.add_app("umbrella")
    github.install("umbrella/docs", installation=9, app=other)
    await client.put(APPS, json=_details(github, client_id=other))
    await client.delete(APP)
    assert await no_access() == ["/acme/docs"]
    assert await _in_state(client, "no_access") == ["/acme/docs"]
    assert await _in_state(client, "succeeded") == []

    # Another one of the same account does, without a sync.
    spare = github.add_app("ACME")
    await client.put(APPS, json=_details(github, client_id=spare))
    assert await no_access() == []
    assert await _in_state(client, "succeeded") == ["/acme/docs"]


async def _reach(client: httpx.AsyncClient) -> dict[str, Any]:
    answer = await client.get(f"{APP}/repositories")
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_the_repositories_of_an_app_are_listed_with_their_libraries(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    github.install("acme/api")
    added = await _add(client, github, "acme/docs")
    assert await _finished(client, added.json()["job_id"]) == "succeeded"
    github.rename("acme/docs", "acme/handbook")  # the library follows GitHub's ID, not the name

    assert await _reach(client) == {
        "install_page": f"{github.page}/installations/new",
        "installations": [
            {
                "account": "acme",
                "page": f"{github.url}/organizations/acme/settings/installations/7",
                "every_repository": False,
                "suspended": False,
                "total": 2,
                "repositories": [
                    {
                        "name": "acme/api",
                        "url": f"{github.url}/acme/api",
                        "private": True,
                        "library": None,
                    },
                    {
                        "name": "acme/handbook",
                        "url": f"{github.url}/acme/handbook",
                        "private": True,
                        "library": "/acme/docs",
                    },
                ],
            }
        ],
    }
    # The token for it opens no contents.
    assert github.asked[-1] == {"permissions": {"metadata": "read"}}


async def test_a_new_repository_under_a_library_s_old_name_is_not_that_library(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    added = await _add(client, github, "acme/docs")
    assert await _finished(client, added.json()["job_id"]) == "succeeded"
    github.rename("acme/docs", "acme/handbook")
    github.install("acme/docs").id = 4242

    [installation] = (await _reach(client))["installations"]
    assert {found["name"]: found["library"] for found in installation["repositories"]} == {
        "acme/handbook": "/acme/docs",
        "acme/docs": None,
    }


async def test_a_public_repository_added_without_the_app_is_a_library_too(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    github.repositories["acme/docs"].public = True
    body = {"url": github.clone_url("acme/docs"), "ref": "next", "include_paths": ["docs/"]}
    assert (await client.post("/api/v1/libraries", json=body)).status_code == 201

    [installation] = (await _reach(client))["installations"]
    [listed] = installation["repositories"]
    assert (listed["private"], listed["library"]) == (False, "/acme/docs")


async def test_every_page_of_the_repositories_is_listed(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    for number in range(249):
        github.install(f"acme/r{number:03}")

    [installation] = (await _reach(client))["installations"]
    names = [repository["name"] for repository in installation["repositories"]]
    assert installation["total"] == len(names) == 250
    assert names == sorted(names)


async def test_every_account_an_app_is_installed_on_is_listed(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    for number in range(100):
        github.install(f"acme/r{number:03}", installation=1000 + number)

    installations = (await _reach(client))["installations"]
    names = {found["name"] for each in installations for found in each["repositories"]}
    assert len(installations) == len(names) == 101


async def test_an_app_that_reads_nothing_says_why(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    github.suspended.add(7)
    [paused] = (await _reach(client))["installations"]
    assert (paused["suspended"], paused["repositories"]) == (True, [])
    assert github.asked == []  # GitHub gives a paused app no token

    github.uninstall("acme/docs")
    assert (await _reach(client))["installations"] == []

    github.deleted = True
    gone = await client.get(f"{APP}/repositories")
    assert (gone.status_code, gone.json()["error"]) == (422, "github_app_gone")


async def test_an_app_says_whether_a_person_or_an_organization_owns_it(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    github.people.add(APP_OWNER)
    await _connect(client, github)
    assert (await client.get(APPS)).json() == _shown(github, organization=False)


async def test_an_app_lost_on_github_is_named_and_others_still_read(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    other = github.add_app("umbrella")
    github.install("umbrella/docs", installation=9, app=other)
    await client.put(APPS, json=_details(github, client_id=other))
    github.deleted = True

    lost = await _place(client, github, "acme/docs")
    assert (lost["installed"], lost["app"]) == (False, None)
    assert (lost["lost"], lost["lost_because"]) == (APP_NAME, "deleted")
    assert (await _place(client, github, "umbrella/docs"))["installed"] is True

    github.deleted = False
    del github.owners[CLIENT_ID]
    assert (await _place(client, github, "acme/docs"))["lost_because"] == "refused"


async def test_a_reader_of_a_library_finds_where_its_app_is_installed(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    assert (await _add(client, github, "acme/docs")).status_code == 201
    path = "/api/v1/libraries/acme/docs/access/installation-page"
    where = f"{github.page}/installations/new"
    found = {"url": where, "installed": True, "suspended": False}
    assert (await client.get(path)).json() == found

    github.suspended.add(7)
    paused = {"url": github.installation_page(7), "installed": False, "suspended": True}
    assert (await client.get(path)).json() == paused
    github.uninstall("acme/docs")
    assert (await client.get(path)).json() == {**found, "installed": False}
    assert (await client.get(path.replace("acme/docs", "acme/none"))).status_code == 404

    github.deleted = True
    assert (await client.get(path)).json()["error"] == "github_app_gone"
    await client.delete(APP)
    assert (await client.get(path)).json()["error"] == "github_app_no_access"


async def test_only_a_known_github_is_asked_whose_a_repository_is(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    # Without an app nothing says that this address is a GitHub: it could be any server inside.
    found = await _place(client, github, "umbrella/docs")

    assert (found["app"], found["organization"]) == (None, None)
    assert github.calls == []


async def test_an_app_that_was_paused_is_named_with_its_page(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    # Not the owner's: a public app of another account may be installed there too.
    github.owners[CLIENT_ID] = "umbrella"
    await _connect(client, github)
    github.suspended.add(7)

    paused = await _place(client, github, "acme/docs")
    assert (paused["installed"], paused["suspended"]) == (False, True)
    # That one installation, on the repository's account, is where it is resumed.
    assert paused["page"] == github.installation_page(7, "acme")
    assert (await _add(client, github, "acme/docs")).json()["error"] == "github_app_suspended"
    # An app that is merely not installed there says less about what to do.
    other = github.add_app("acme")
    await client.put(APPS, json=_details(github, client_id=other))
    assert (await _add(client, github, "acme/docs")).json()["error"] == "github_app_suspended"

    github.suspended.clear()
    assert (await _place(client, github, "acme/docs"))["installed"] is True


async def test_an_app_github_does_not_answer_now_stops_no_other(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    other = github.add_app("umbrella")
    github.install("umbrella/docs", installation=9, app=other)
    await client.put(APPS, json=_details(github, client_id=other))
    github.limited.add(CLIENT_ID)  # the first one asked

    assert (await _place(client, github, "umbrella/docs"))["installed"] is True
    added = await _add(client, github, "umbrella/docs")
    assert added.status_code == 201, added.text
    assert await _finished(client, added.json()["job_id"]) == "succeeded"

    # The one that may read a repository is waited for, not taken for one that does not.
    asked = await client.post(f"{APPS}/installation", json={"url": github.clone_url("acme/docs")})
    assert asked.json()["error"] == "github_unavailable"
    assert (await _add(client, github, "acme/docs")).json()["error"] == "github_unavailable"

    # Nor does another account's hide the owner's.
    github.limited = {other}
    github.uninstall("acme/docs")
    assert (await _place(client, github, "acme/docs"))["app"] == APP_NAME


async def test_a_library_another_app_took_over_is_read_while_the_first_is_not_answered(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    added = await _add(client, github, "acme/docs")
    assert await _finished(client, added.json()["job_id"]) == "succeeded"

    spare = github.add_app("ACME")
    github.repositories["acme/docs"].app = spare
    github.repositories["acme/docs"].installation = 8
    await client.put(APPS, json=_details(github, client_id=spare))
    github.opens.clear()  # the token the first app was given
    github.limited.add(CLIENT_ID)
    answer = await client.post("/api/v1/libraries/acme/docs/versions", json={"ref": "v1.4.0"})
    assert answer.is_success, answer.text


@pytest.mark.parametrize("disconnected", [False, True])
async def test_a_library_counts_for_the_app_that_took_it_over(
    client: httpx.AsyncClient, github: FakeGitHubApp, *, disconnected: bool
) -> None:
    await _connect(client, github)
    added = await _add(client, github, "acme/docs")
    assert await _finished(client, added.json()["job_id"]) == "succeeded"

    public = github.add_app("umbrella")  # another account's, installed on this one
    github.repositories["acme/docs"].app = public
    github.repositories["acme/docs"].installation = 8
    await client.put(APPS, json=_details(github, client_id=public))
    github.opens.clear()  # the token the first app was given
    github.limited.add(CLIENT_ID)  # GitHub does not say whether it reads the library
    if disconnected:
        assert (await client.delete(APP)).status_code == 204
    synced = await client.post("/api/v1/libraries/acme/docs/sync")
    assert synced.is_success, synced.text
    assert (await _libraries(client))[public] == 1

    await client.delete(APP)
    assert await _libraries(client) == {public: 1}
    assert (await client.get("/api/v1/jobs/latest")).json()["no_access"] == []


@pytest.mark.parametrize("another", [False, True])
async def test_an_installation_that_is_gone_is_asked_about_once(
    client: httpx.AsyncClient, github: FakeGitHubApp, *, another: bool
) -> None:
    await _connect(client, github)
    added = await _add(client, github, "acme/docs")
    assert await _finished(client, added.json()["job_id"]) == "succeeded"
    if another:  # else the same app, installed again
        github.repositories["acme/docs"].app = github.add_app("ACME")
        details = _details(github, client_id=github.repositories["acme/docs"].app)
        await client.put(APPS, json=details)
    github.repositories["acme/docs"].installation = 8

    async def asked_about_the_old_one() -> bool:
        github.opens.clear()  # every token has to be a new one
        github.calls.clear()
        synced = await client.post("/api/v1/libraries/acme/docs/sync")
        assert synced.is_success, synced.text
        assert any("/installations/8/" in call for call in github.calls)
        return any("/installations/7/" in call for call in github.calls)

    assert await asked_about_the_old_one()
    assert not await asked_about_the_old_one()


async def _libraries(client: httpx.AsyncClient) -> dict[str, int]:
    apps = (await client.get(APPS)).json()["apps"]
    return {app["client_id"]: app["libraries"] for app in apps}


async def test_a_library_belongs_to_the_account_of_its_repository_whatever_its_id(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    added = await _add(client, github, "acme/docs", library_id="/internal/docs")
    assert added.status_code == 201, added.text
    assert await _finished(client, added.json()["job_id"]) == "succeeded"

    async def no_access() -> list[str]:
        return (await client.get("/api/v1/jobs/latest")).json()["no_access"]

    other = github.add_app("internal")  # the ID names it, the repository does not
    await client.put(APPS, json=_details(github, client_id=other))
    await client.delete(APP)
    assert await no_access() == ["/internal/docs"]

    spare = github.add_app("ACME")
    apps = (await client.put(APPS, json=_details(github, client_id=spare))).json()["apps"]
    assert {app["client_id"]: app["libraries"] for app in apps} == {other: 0, spare: 1}
    assert await no_access() == []


async def test_a_library_is_looked_for_where_it_is_read_after_a_rename(
    client: httpx.AsyncClient, github: FakeGitHubApp
) -> None:
    await _connect(client, github)
    added = await _add(client, github, "acme/docs")
    assert await _finished(client, added.json()["job_id"]) == "succeeded"
    github.rename("acme/docs", "acme/handbook")
    github.install("acme/docs", installation=None).id = 4242  # another one, out of the app's reach

    page = await client.get("/api/v1/libraries/acme/docs/access/installation-page")
    assert page.json()["installed"] is True
    body = {"url": github.clone_url("acme/docs")}
    assert (await _place(client, github, "acme/docs"))["installed"] is False
    of_it = await client.post(f"{APPS}/installation", json={**body, "library": "/acme/docs"})
    assert of_it.json()["installed"] is True
    assert (await client.post("/api/v1/libraries/acme/docs/sync")).is_success

    # One that is no library yet is asked about by its address.
    new = await client.post(f"{APPS}/installation", json={**body, "library": "/acme/none"})
    assert new.json()["installed"] is False
