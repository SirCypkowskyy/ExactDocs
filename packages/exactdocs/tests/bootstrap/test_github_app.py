"""The GitHub App through the whole app: settings, every path to git, and who may use it."""

import asyncio
import hashlib
import hmac
import json
import logging
import shutil
from collections.abc import AsyncGenerator, AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from pydantic_settings import SettingsError
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.git import wire_github_app
from exactdocs.bootstrap._wire.git._system import locate_git
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.secrets.constants import CREDENTIALS_KEY_PURPOSE
from exactdocs.bootstrap.secrets.instance import secret_box
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.settings._github_app import GitHubAppSettings
from exactdocs.bootstrap.storage.database import migrate, open_database
from exactdocs.identity.constants import SESSION_COOKIE
from exactdocs.ingestion.adapters.driven.github_app import (
    ConnectedGitHubApps,
    GitHubAppGit,
    GitHubAppReader,
)
from exactdocs.ingestion.adapters.driven.sqlite import SqliteCredentialVault
from exactdocs.ingestion.models import (
    AccessToken,
    Credential,
    GitHubAppAccess,
    PathSelection,
    RepositoryUrl,
)
from fake_github_app import CLIENT_ID, FakeGitHubApp, fake_github_app, github_handler
from fixture_repo import DocsRepo, git
from forward_proxy import clear_outbound, forward_proxy
from tls_stand_in import company_ca, https_server

LIBRARY = "/api/v1/libraries/acme/docs"
APP = {"kind": "github_app"}
PHRASE = "a long enough passphrase"


@pytest.fixture
def github(docs_repo: DocsRepo, tmp_path: Path) -> Iterator[FakeGitHubApp]:
    with fake_github_app(docs_repo.path, tmp_path / "github") as server:
        yield server


@asynccontextmanager
async def _running(settings: Settings) -> AsyncGenerator[Container]:
    container = Container.build(settings)
    async with container.running():
        yield container


@pytest.fixture
async def container(
    demo_catalog: dict[str, str], github: FakeGitHubApp
) -> AsyncIterator[Container]:
    del demo_catalog
    async with _running(Settings(github_app=GitHubAppSettings(**github.settings()))) as built:
        yield built


def _client(container: Container, **options: object) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(container)),
        base_url="http://localhost",
        **options,  # ty: ignore[invalid-argument-type]
    )


@pytest.fixture
async def client(
    container: Container, demo_catalog: dict[str, str]
) -> AsyncIterator[httpx.AsyncClient]:
    async with _client(container, cookies=demo_catalog) as found:
        yield found


async def _job(client: httpx.AsyncClient, job_id: str) -> dict:
    for _ in range(3000):
        job = (await client.get(f"/api/v1/jobs/{job_id}")).json()
        if job["state"] in {"succeeded", "failed"}:
            return job
        await asyncio.sleep(0.02)
    raise AssertionError


async def _stored(container: Container, github: FakeGitHubApp) -> Credential | None:
    vault = SqliteCredentialVault(
        engine=container.engine, box=secret_box(container.settings, CREDENTIALS_KEY_PURPOSE)
    )
    return await vault.load("/acme/docs", github.url)


async def _add(client: httpx.AsyncClient, github: FakeGitHubApp, credential: object) -> None:
    body = {
        "url": github.clone_url("acme/docs"),
        "ref": "next",
        "include_paths": ["docs/"],
        "credential": credential,
    }
    added = await client.post("/api/v1/libraries", json=body)
    assert added.status_code == 201, added.text
    assert (await _job(client, added.json()["job_id"]))["state"] == "succeeded"


class _OtherKey:
    """Seals with a key the instance does not have."""

    def seal(self, plaintext: str) -> str:
        del plaintext
        return "sealed elsewhere"

    def open(self, sealed: str) -> str:
        raise NotImplementedError(sealed)


def _push(github: FakeGitHubApp, to: str) -> None:
    git("update-ref", "refs/heads/next", to, cwd=github.root / "acme" / "docs")


async def _deliver_push(client: httpx.AsyncClient) -> httpx.Response:
    """Push to the branch ``next`` through the library's webhook, as GitHub does."""
    secret = (await client.put(f"{LIBRARY}/webhook")).json()["secret"]
    push = json.dumps({"ref": "refs/heads/next", "deleted": False}).encode()
    signature = hmac.new(secret.encode(), push, hashlib.sha256).hexdigest()
    return await client.post(
        "/api/v1/webhooks/acme/docs",
        content=push,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "push",
            "X-GitHub-Delivery": "d-1",
            "X-Hub-Signature-256": f"sha256={signature}",
        },
    )


async def test_every_way_to_git_works_and_nothing_secret_leaves_memory(
    client: httpx.AsyncClient,
    container: Container,
    github: FakeGitHubApp,
    isolated_data_dir: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    asked = {"url": github.clone_url("acme/docs"), "credential": APP}
    checked = await client.post("/api/v1/repositories/check", json=asked)
    refs = await client.post("/api/v1/repositories/refs", json=asked)
    preview = await client.post(
        "/api/v1/repositories/preview", json={**asked, "ref": "next", "include_paths": ["docs/"]}
    )
    assert [r.status_code for r in (checked, refs, preview)] == [200] * 3, preview.text
    await _add(client, github, APP)

    # From here on nobody sends a credential.
    version = await client.post(f"{LIBRARY}/versions", json={"ref": "v1.4.0"})
    assert (await _job(client, version.json()["job_id"]))["state"] == "succeeded"

    _push(github, "refs/heads/main")
    by_hand = await client.post(f"{LIBRARY}/sync")
    job = await _job(client, by_hand.headers["Location"].rsplit("/", 1)[-1])
    assert job["state"] == "succeeded", job

    _push(github, "refs/tags/v1.3.0")
    pushed = await _deliver_push(client)
    assert (await _job(client, pushed.json()["job_ids"][0]))["state"] == "succeeded"

    schedule = {"tag_pattern": None, "sync_branches": True, "interval_minutes": 60}
    assert (await client.put(f"{LIBRARY}/auto-sync", json=schedule)).status_code == 200
    queued = await container.ingestion.run_scheduled_checks()
    newest = (await client.get(f"{LIBRARY}/jobs")).json()["jobs"]
    # Done before the disk is searched: a running git reads its token from a private file.
    states = [(await _job(client, found["id"]))["state"] for found in newest]
    assert set(states) == {"succeeded"}, (queued, newest)
    assert (await client.get(f"{LIBRARY}/auto-sync")).json()["last_error"] is None

    assert (await client.get(f"{LIBRARY}/access")).json() == {
        "private": True,
        "credential": "github_app",
    }
    assert await _stored(container, github) == GitHubAppAccess(
        installation_id=7, repository_id=1000, client_id=CLIENT_ID
    )
    assert all(body["permissions"] == {"contents": "read"} for body in github.asked)
    key_line = github.pem.splitlines()[5]
    texts = [checked.text, refs.text, preview.text, str(job), caplog.text]
    texts += [(await client.get(path)).text for path in (LIBRARY, f"{LIBRARY}/jobs")]
    texts += [str(record.__dict__) for record in caplog.records]
    for hidden in (key_line, *github.issued):
        assert not any(hidden in text for text in texts)
        for file in isolated_data_dir.rglob("*"):  # ruff: ignore[blocking-path-call-in-async-function]
            assert not file.is_file() or hidden.encode() not in file.read_bytes(), file


@pytest.fixture
async def database() -> AsyncIterator[AsyncEngine]:
    engine = open_database(Settings())
    await migrate(engine)
    yield engine
    await engine.dispose()


async def test_a_public_repository_that_took_the_old_name_is_never_read(
    github: FakeGitHubApp, tmp_path: Path, database: AsyncEngine
) -> None:
    # Git sends a token only when asked, and a public repository never asks.
    settings = Settings(github_app=GitHubAppSettings(**github.settings()))
    app = wire_github_app(settings, database).app
    reader = GitHubAppGit(git=locate_git(settings, tmp_path / "work"), app=app)
    url = RepositoryUrl.parse(github.clone_url("acme/docs"))
    access = await app.connect(url)
    ours = git("rev-parse", "HEAD", cwd=github.root / "acme/docs")
    github.rename("acme/docs", "acme/handbook")
    shutil.copytree(github.root / "acme/handbook", github.root / "acme/docs")
    (github.root / "acme/docs/planted.md").write_text("# Planted\n")
    git("add", ".", cwd=github.root / "acme/docs")
    who = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    git(*who, "commit", "-qm", "planted", cwd=github.root / "acme/docs")
    github.install("acme/docs", installation=None).public = True

    refs = await reader.list_refs(url, "HEAD", credential=access)
    assert [ref.sha for ref in refs.refs] == [ours]

    github.rename("acme/handbook", "acme/guides")  # the kept address is out of date once more
    shutil.copytree(github.root / "acme/docs", github.root / "acme/handbook")
    github.install("acme/handbook", installation=None).public = True
    async with reader.fetch(url, ours, PathSelection(), credential=access) as folder:
        assert folder.is_dir()
    assert github.git_seen[-1][1] is not None  # read with the token, so from the private one


async def test_sending_the_app_again_keeps_the_library_on_its_repository(
    client: httpx.AsyncClient, container: Container, github: FakeGitHubApp
) -> None:
    await _add(client, github, APP)
    bound = await _stored(container, github)
    github.rename("acme/docs", "acme/handbook")
    shutil.copytree(github.root / "acme/handbook", github.root / "acme/docs")
    github.install("acme/docs").id = 4242  # another one took the name, and the app reads it too

    kept = await client.put(f"{LIBRARY}/credential", json={"credential": APP})
    added = await client.post(f"{LIBRARY}/versions", json={"ref": "v1.4.0", "credential": APP})

    assert (kept.status_code, added.is_success) == (200, True), (kept.text, added.text)
    assert await _stored(container, github) == bound

    # The refs to choose from are the library's own, not those of the one at its old address.
    git("branch", "another", cwd=github.root / "acme/docs")
    asked = {"url": github.clone_url("acme/docs"), "credential": APP}

    async def branches(**more: str) -> list[str]:
        listed = await client.post("/api/v1/repositories/refs", json={**asked, **more})
        assert listed.status_code == 200, listed.text
        return [branch["name"] for branch in listed.json()["branches"]]

    assert "another" in await branches()
    assert "another" not in await branches(library="/acme/docs")

    github.repositories["acme/handbook"].installation = None  # the library's own is out of reach
    for refused in (
        await client.put(f"{LIBRARY}/credential", json={"credential": APP}),
        await client.post(f"{LIBRARY}/versions", json={"ref": "v1.5.0", "credential": APP}),
    ):
        assert (refused.status_code, refused.json()["error"]) == (422, "github_app_no_access")
    assert await _stored(container, github) == bound


async def test_a_library_switches_to_the_app_and_its_token_is_deleted(
    client: httpx.AsyncClient, container: Container, github: FakeGitHubApp
) -> None:
    github.opens["pasted-token"] = {github.repositories["acme/docs"].id}
    await _add(client, github, {"kind": "token", "token": "pasted-token"})
    assert await _stored(container, github) == AccessToken(token="pasted-token")
    versions = (await client.get(LIBRARY)).json()["versions"]

    github.repositories["acme/docs"].installation = None
    refused = await client.put(f"{LIBRARY}/credential", json={"credential": APP})
    assert (refused.status_code, refused.json()["error"]) == (422, "github_app_no_access")
    assert await _stored(container, github) == AccessToken(token="pasted-token")  # unchanged

    github.repositories["acme/docs"].installation = 7
    switched = await client.put(f"{LIBRARY}/credential", json={"credential": APP})

    assert (switched.status_code, switched.json()) == (
        200,
        {"private": True, "credential": "github_app"},
    )
    assert isinstance(await _stored(container, github), GitHubAppAccess)
    assert (await client.get(LIBRARY)).json()["versions"] == versions
    assert (await client.post(f"{LIBRARY}/sync")).status_code == 200


async def test_only_an_admins_session_may_use_the_app_but_a_contributor_may_sync(
    client: httpx.AsyncClient, container: Container, github: FakeGitHubApp
) -> None:
    await _add(client, github, APP)
    bob = {"username": "bob", "password": PHRASE}
    assert (await client.post("/api/v1/users", json=bob)).status_code == 201
    grant = {"kind": "user", "subject": "bob", "role": "admin"}
    assert (await client.put(f"{LIBRARY}/grants", json=grant)).status_code == 200
    token = (await client.post("/api/v1/tokens", json={"name": "ci"})).json()["token"]
    github.calls.clear()
    body = {"url": github.clone_url("acme/docs"), "credential": APP}
    requests = [
        ("POST", "/api/v1/repositories/check", body),
        ("POST", "/api/v1/repositories/refs", body),
        ("POST", "/api/v1/repositories/preview", {**body, "ref": "next"}),
        ("POST", "/api/v1/libraries", body),
        ("POST", f"{LIBRARY}/versions", {"ref": "v1.4.0", "credential": APP}),
        ("PUT", f"{LIBRARY}/credential", {"credential": APP}),
    ]

    async with (
        _client(container) as person,
        _client(container, headers={"Authorization": f"Bearer {token}"}) as api,
    ):
        signed_in = await person.post("/api/v1/session", json=bob)
        assert person.cookies[SESSION_COOKIE], signed_in.text
        as_bob = [await person.request(m, path, json=sent) for m, path, sent in requests]
        as_token = [await api.request(m, path, json=sent) for m, path, sent in requests]
        assert github.calls == []  # refused before GitHub is asked: nothing is given away
        synced = await person.post(f"{LIBRARY}/sync")
        version = await person.post(f"{LIBRARY}/versions", json={"ref": "v1.4.0"})

    assert [r.status_code for r in as_bob] == [403] * 6
    assert len({r.json()["message"] for r in as_bob}) == 1
    assert [r.status_code for r in as_token] == [401] * 6
    assert (synced.status_code, version.status_code) == (200, 202), version.text


async def test_who_may_ask_about_the_app(
    client: httpx.AsyncClient, container: Container, github: FakeGitHubApp
) -> None:
    bob = {"username": "bob", "password": PHRASE}
    assert (await client.post("/api/v1/users", json=bob)).status_code == 201
    token = (await client.post("/api/v1/tokens", json={"name": "ci"})).json()["token"]

    async with (
        _client(container) as person,
        _client(container, headers={"Authorization": f"Bearer {token}"}) as api,
        _client(container) as nobody,
    ):
        await person.post("/api/v1/session", json=bob)
        app = [await c.get("/api/v1/github-apps") for c in (client, person, api, nobody)]
        assert github.calls == []  # the form does not wait for GitHub
        pages = [
            await c.get(f"/api/v1/github-apps/{CLIENT_ID}/repositories")
            for c in (client, person, nobody)
        ]

    assert [r.status_code for r in app] == [200, 403, 401, 401]
    assert app[0].json()["apps"][0]["base_url"] == github.url
    assert [r.status_code for r in pages] == [200, 403, 401]
    assert pages[0].json()["install_page"] == f"{github.page}/installations/new"


async def test_only_an_admin_learns_where_the_app_is_installed(
    client: httpx.AsyncClient, container: Container, github: FakeGitHubApp
) -> None:
    path = "/api/v1/github-apps/installation"
    bob = {"username": "bob", "password": PHRASE}
    assert (await client.post("/api/v1/users", json=bob)).status_code == 201
    docs, secret = ({"url": github.clone_url(name)} for name in ("acme/docs", "acme/secret"))

    async with _client(container) as person, _client(container) as nobody:
        await person.post("/api/v1/session", json=bob)
        refused = [(await c.post(path, json=docs)).status_code for c in (person, nobody)]
    assert (refused, github.calls) == ([403, 401], [])

    assert (await client.post(path, json=docs)).json()["installed"] is True
    assert (await client.post(path, json=secret)).json()["installed"] is False
    github.uninstall("acme/docs")
    assert (await client.post(path, json=docs)).json()["installed"] is False
    elsewhere = await client.post(path, json={"url": "https://git.example/acme/docs"})
    assert elsewhere.json()["app"] is None  # another GitHub: this app is not one for it


async def test_a_stored_credential_that_cannot_be_read_names_no_kind(
    client: httpx.AsyncClient, container: Container, github: FakeGitHubApp
) -> None:
    await _add(client, github, APP)
    other = SqliteCredentialVault(engine=container.engine, box=_OtherKey())
    await other.save("/acme/docs", github.url, AccessToken(token="t"))

    answer = await client.get(f"{LIBRARY}/access")

    assert answer.json() == {"private": True, "credential": None}


async def test_without_an_app_the_kind_is_refused_and_github_is_not_asked(
    demo_catalog: dict[str, str], github: FakeGitHubApp
) -> None:
    async with _running(Settings()) as built, _client(built, cookies=demo_catalog) as client:
        body = {"url": github.clone_url("acme/docs"), "credential": APP}
        refused = await client.post("/api/v1/repositories/check", json=body)
        app = await client.get("/api/v1/github-apps")
        page = await client.get(f"/api/v1/github-apps/{CLIENT_ID}/repositories")

    assert (app.status_code, app.json()) == (200, {"apps": []})
    assert (page.status_code, page.json()["error"]) == (422, "github_app_not_configured")
    assert (refused.status_code, refused.json()["error"]) == (422, "github_app_not_configured")
    assert github.calls == []


async def test_a_library_of_an_app_that_was_taken_away_says_so(
    demo_catalog: dict[str, str], github: FakeGitHubApp
) -> None:
    configured = Settings(github_app=GitHubAppSettings(**github.settings()))
    async with _running(configured) as built, _client(built, cookies=demo_catalog) as client:
        await _add(client, github, APP)
    async with _running(Settings()) as built, _client(built, cookies=demo_catalog) as client:
        synced = await client.post(f"{LIBRARY}/sync")
        served = await client.get(f"{LIBRARY}/articles", params={"ref": "next"})

    assert (synced.status_code, synced.json()["error"]) == (422, "github_app_not_configured")
    assert served.json()["articles"]


# ----------------------------------------------------------------- settings


def _wired(settings: Settings) -> GitHubAppReader | None:
    """The app of the settings."""
    app = wire_github_app(settings, open_database(settings)).app
    assert isinstance(app, ConnectedGitHubApps)
    return app.configured


@pytest.mark.parametrize(
    ("base_url", "api_url"),
    [
        ("https://github.com", "https://api.github.com"),
        ("https://github.com/", "https://api.github.com"),
        ("https://acme.ghe.com", "https://api.acme.ghe.com"),
        ("https://github.corp.example", "https://github.corp.example/api/v3"),
    ],
)
def test_the_api_address_follows_from_the_base_url(
    github: FakeGitHubApp, base_url: str, api_url: str
) -> None:
    settings = github.settings() | {"base_url": base_url}

    app = _wired(Settings(github_app=GitHubAppSettings(**settings)))

    assert isinstance(app, GitHubAppReader)
    assert app.api.api_url == api_url
    assert app.base_url == base_url.rstrip("/")


def test_the_key_comes_from_the_environment_or_a_file(
    github: FakeGitHubApp, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "app.pem"
    file.write_text(github.pem)
    monkeypatch.setenv("EXACTDOCS_GITHUB_APP__CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("EXACTDOCS_GITHUB_APP__PRIVATE_KEY_FILE", str(file))
    assert isinstance(_wired(Settings()), GitHubAppReader)

    monkeypatch.setenv("EXACTDOCS_GITHUB_APP__PRIVATE_KEY_FILE", "")
    monkeypatch.setenv("EXACTDOCS_GITHUB_APP__PRIVATE_KEY", github.pem)
    settings = Settings()
    assert isinstance(_wired(settings), GitHubAppReader)
    assert github.pem.splitlines()[5] not in repr(settings) + settings.model_dump_json()

    for name in ("CLIENT_ID", "PRIVATE_KEY"):  # as a Compose file passes unset variables
        monkeypatch.setenv(f"EXACTDOCS_GITHUB_APP__{name}", "")
    assert Settings().github_app is None


def test_an_unusable_key_stops_the_start_naming_the_setting(tmp_path: Path) -> None:
    wrong = tmp_path / "wrong.pem"
    wrong.write_text("s3cr3t")
    inline = GitHubAppSettings(client_id="x", private_key=SecretStr("s3cr3t"))
    from_file = GitHubAppSettings(client_id="x", private_key_file=wrong)
    missing = GitHubAppSettings(client_id="x", private_key_file=tmp_path / "missing.pem")

    said = []
    for config in (inline, from_file, missing):
        with pytest.raises(StartupError) as failed:
            Container.build(Settings(github_app=config))
        said.append(str(failed.value))

    assert said[0].startswith("EXACTDOCS_GITHUB_APP__PRIVATE_KEY is unusable")
    assert said[1].startswith("EXACTDOCS_GITHUB_APP__PRIVATE_KEY_FILE is unusable")
    assert said[2].startswith("EXACTDOCS_GITHUB_APP__PRIVATE_KEY_FILE names a file that cannot")
    assert not any("s3cr3t" in message for message in said)


def test_half_a_configuration_and_a_key_in_the_file_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    both = {"private_key": "k", "private_key_file": "f"}
    for wrong in ({}, both, {"private_key": "k", "base_url": "http://github.example"}):
        with pytest.raises(ValidationError):
            GitHubAppSettings.model_validate({"client_id": "x", **wrong})

    file = tmp_path / "exactdocs.toml"
    file.write_text('[github_app]\nclient_id = "x"\nprivate_key = "s3cr3t"\n')
    monkeypatch.setenv("EXACTDOCS_CONFIG_FILE", str(file))
    with pytest.raises(SettingsError, match=r"github_app\.private_key") as failed:
        Settings()
    assert "s3cr3t" not in str(failed.value)


async def test_github_is_reached_through_the_proxy_trusting_the_ca_bundle(
    docs_repo: DocsRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clear_outbound(monkeypatch)
    company = company_ca(tmp_path / "ca", ["github.example.test"])
    with fake_github_app(docs_repo.path, tmp_path / "github") as github:
        github.url = "https://github.example.test"
        with (
            https_server(company, github_handler(github)) as address,
            forward_proxy({"github.example.test:443": address}) as proxy,
        ):
            settings = Settings(
                data_dir=tmp_path / "data",
                github_app=GitHubAppSettings(**github.settings()),
                https_proxy=SecretStr(proxy.url),
                ca_bundle=company.bundle,
            )
            async with _running(settings) as built:
                url = RepositoryUrl.parse(github.clone_url("acme/docs"))
                remote = built.ingestion.list_repository_refs.remote  # ty: ignore[missing-attribute]
                access = await remote.app.connect(url)
                refs = await remote.list_refs(url, "HEAD", credential=access)

    assert refs.default_branch == "main"
    assert proxy.hosts() == {"github.example.test:443"}
