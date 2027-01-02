"""Steps for the GitHub App: a stand-in GitHub that issues tokens and serves git to them."""

import asyncio
import base64
import tempfile
from contextlib import ExitStack
from datetime import timedelta
from http import HTTPStatus
from pathlib import Path

from behave import given, then, when
from behave.runner import Context
from fastapi.testclient import TestClient
from httpx import Response

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.settings._github_app import GitHubAppSettings
from exactdocs.identity.constants import SESSION_COOKIE
from fake_github_app import CLIENT_ID, fake_github_app
from steps.http_steps import DEMO_COOKIE, store_demo_catalog
from steps.import_steps import wait_for_job

LIBRARY = "/acme/docs"
BRANCH = "next"
BOB_PHRASE = "bob's long passphrase"
APP = {"kind": "github_app"}
PASTED = "pasted-token"


@given('the instance is configured with a GitHub App installed on "acme/docs"')
def step_configured(context: Context) -> None:
    start_instance(context, configured=True)


def start_instance(context: Context, *, configured: bool) -> None:
    """Serve an instance beside a stand-in GitHub, with or without its app in the settings."""
    stack = ExitStack()
    context.add_cleanup(stack.close)
    root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="exactdocs-github-")))
    context.github = stack.enter_context(fake_github_app(context.fixture_repo.path, root))
    data = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="exactdocs-")))
    app = GitHubAppSettings(**context.github.settings()) if configured else None
    settings = Settings(data_dir=data, github_app=app)
    asyncio.run(store_demo_catalog(settings))
    context.data_dir = data
    # The system git, as in production: only a stand-in GitHub, nothing replaced in the app.
    context.client = stack.enter_context(
        TestClient(
            create_app(Container.build(settings)),
            base_url="http://localhost",
            cookies={SESSION_COOKIE: DEMO_COOKIE},
        )
    )


def _add(context: Context, name: str, credential: dict | None = None) -> None:
    context.response = context.client.post(
        "/api/v1/libraries",
        json={
            "url": context.github.clone_url(name),
            "ref": BRANCH,
            "include_paths": ["docs/"],
            "credential": credential or APP,
        },
    )


@when('an instance admin adds the repository "{name}" with the GitHub App')
def step_add_other(context: Context, name: str) -> None:
    _add(context, name)


@then('the library "{library}" is read')
def step_other_is_read(context: Context, library: str) -> None:
    assert context.response.status_code == HTTPStatus.CREATED, context.response.text
    job = wait_for_job(context, context.response.json()["job_id"])
    assert (job["state"], job["library"]) == ("succeeded", library), job


@given('the library "/acme/docs" was added through the GitHub App')
@when('an instance admin adds "acme/docs" with the credential kind "github_app"')
def step_add(context: Context) -> None:
    _add(context, "acme/docs")
    assert context.response.status_code == HTTPStatus.CREATED, context.response.text
    job = wait_for_job(context, context.response.json()["job_id"])
    assert job["state"] == "succeeded", job


@given('the library "/acme/docs" was added through the GitHub App more than one hour ago')
def step_added_long_ago(context: Context) -> None:
    """Issue tokens about to expire: each is too old for the next use, as after an hour."""
    context.github.lifetime = timedelta(minutes=1)
    step_add(context)
    context.github.lifetime = timedelta(hours=1)
    context.github.opens.clear()  # GitHub has ended them
    context.old_tokens = list(context.github.issued)
    context.git_before = len(context.github.git_seen)
    _push(context)


def _push(context: Context) -> None:
    """Move the branch, so a sync has something to fetch."""
    copy = context.github.root / "acme" / "docs"
    context.fixture_git("update-ref", f"refs/heads/{BRANCH}", "refs/heads/main", cwd=copy)


@then('the library "/acme/docs" is imported')
def step_imported(context: Context) -> None:
    assert context.job["done"] == context.job["total"] > 0, context.job


@then('no access token is stored for the library "/acme/docs"')
def step_no_token_stored(context: Context) -> None:
    access = context.client.get(f"/api/v1/libraries{LIBRARY}/access")
    assert access.json() == {"private": True, "credential": "github_app"}, access.text
    stored = b"".join(p.read_bytes() for p in context.data_dir.rglob("*.*db*"))
    assert stored, "the database was not found"
    assert context.github.issued
    assert not any(token.encode() in stored for token in context.github.issued)


@when("its branch version is synced")
def step_sync(context: Context) -> None:
    context.response = context.client.post(f"/api/v1/libraries{LIBRARY}/sync")
    assert context.response.status_code == HTTPStatus.ACCEPTED, context.response.text
    wait_for_job(context, context.response.headers["Location"].rsplit("/", 1)[-1])


@then("the sync succeeds with a newly issued token")
def step_new_token(context: Context) -> None:
    assert context.job["state"] == "succeeded", context.job
    sent = [
        base64.b64decode(authorization.removeprefix("Basic ")).decode().partition(":")[2]
        for _, authorization in context.github.git_seen[context.git_before :]
        if authorization is not None
    ]
    assert sent
    assert not set(sent) & set(context.old_tokens)


@when('an instance admin checks "{name}" with the credential kind "github_app"')
def step_check(context: Context, name: str) -> None:
    context.response = context.client.post(
        "/api/v1/repositories/check",
        json={"url": context.github.clone_url(name), "credential": APP},
    )


@then("the message says to install the app on that repository")
def step_message(context: Context) -> None:
    assert "install it on that repository" in context.response.json()["message"]


@given('the GitHub App is also installed on "acme/secret"')
def step_also_installed(context: Context) -> None:
    context.github.install("acme/secret")


@given('"bob" may create libraries but is not an instance admin')
def step_bob(context: Context) -> None:
    admin = context.client.cookies.get(SESSION_COOKIE)
    body = {"username": "bob", "password": BOB_PHRASE}
    created = context.client.post("/api/v1/users", json={**body, "role": "user"})
    assert created.status_code == HTTPStatus.CREATED, created.text
    request = context.client.build_request("POST", "/api/v1/session", json=body)
    request.headers.pop("cookie", None)
    signed_in = context.client.send(request)
    context.bob = signed_in.cookies.get(SESSION_COOKIE)
    context.client.cookies.clear()
    context.client.cookies.set(SESSION_COOKIE, admin)
    # He gets as far as the repository without the app: he may create libraries.
    tried = _as_bob(context, {"url": context.github.clone_url("acme/secret")})
    assert tried.json()["error"] == "repository_auth_required", tried.text


def _as_bob(context: Context, body: dict) -> Response:
    request = context.client.build_request("POST", "/api/v1/libraries", json=body)
    request.headers["cookie"] = f"{SESSION_COOKIE}={context.bob}"
    return context.client.send(request)


@when('"bob" adds "acme/secret" with the credential kind "github_app"')
def step_bob_adds(context: Context) -> None:
    url = context.github.clone_url("acme/secret")
    context.response = _as_bob(context, {"url": url, "credential": APP})


@then("the request is refused as forbidden")
def step_forbidden(context: Context) -> None:
    assert context.response.status_code == HTTPStatus.FORBIDDEN, context.response.text


@then("GitHub was asked nothing about it")
def step_not_asked(context: Context) -> None:
    assert context.github.calls == []


@when('the app is uninstalled from "acme/docs" and the library is synced')
def step_uninstalled(context: Context) -> None:
    context.github.uninstall("acme/docs")
    context.response = context.client.post(f"/api/v1/libraries{LIBRARY}/sync")


@when("the app is suspended on GitHub and the library is synced")
def step_suspended(context: Context) -> None:
    context.github.suspended.add(context.github.repositories["acme/docs"].installation)
    context.response = context.client.post(f"/api/v1/libraries{LIBRARY}/sync")


@then("the message says to unsuspend the app, not to install it")
def step_unsuspend(context: Context) -> None:
    message = context.response.json()["message"]
    assert "unsuspend it there" in message, message
    assert "install" not in message, message


@then('the sync fails with "{code}"')
def step_sync_fails(context: Context, code: str) -> None:
    assert context.response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, context.response.text
    assert context.response.json()["error"] == code, context.response.text


@then('the versions of "/acme/docs" already imported are still served')
def step_still_served(context: Context) -> None:
    articles = context.client.get(f"/api/v1/libraries{LIBRARY}/articles", params={"ref": BRANCH})
    assert articles.json()["articles"], articles.text


@when("an instance admin asks whether the instance has a GitHub App")
def step_ask_app(context: Context) -> None:
    context.response = context.client.get("/api/v1/github-apps")


@then("the answer names the GitHub the app reads repositories on")
def step_names_github(context: Context) -> None:
    (app,) = context.response.json()["apps"]
    assert (app["base_url"], app["origin"]) == (context.github.url, "configuration"), app


@then("the answer holds no secret")
def step_no_secret(context: Context) -> None:
    assert context.github.pem.splitlines()[5] not in context.response.text


@when("an instance admin asks where the GitHub App is installed")
def step_ask_page(context: Context) -> None:
    context.response = context.client.get(f"/api/v1/github-apps/{CLIENT_ID}/repositories")


@then("the answer is the app's installation page on GitHub")
def step_page(context: Context) -> None:
    page = f"{context.github.page}/installations/new"
    assert context.response.json()["install_page"] == page, context.response.text


@then('"{name}" is listed as a repository of "{account}", and "{other}" is not')
def step_repositories(context: Context, name: str, account: str, other: str) -> None:
    [installation] = context.response.json()["installations"]
    names = [repository["name"] for repository in installation["repositories"]]
    assert (installation["account"], names) == (account, [name]), context.response.text
    assert other not in names


@when('an instance admin asks whether the app is installed on "{name}"')
def step_ask_installed(context: Context, name: str) -> None:
    body = {"url": context.github.clone_url(name)}
    context.response = context.client.post("/api/v1/github-apps/installation", json=body)


@when('the app is uninstalled from "acme/docs" on GitHub')
def step_uninstall(context: Context) -> None:
    context.github.uninstall("acme/docs")


@then("the answer is that it is installed")
def step_is_installed(context: Context) -> None:
    assert context.response.json()["installed"] is True, context.response.text


@then("the answer is that it is not installed")
def step_is_not_installed(context: Context) -> None:
    assert context.response.json()["installed"] is False, context.response.text


@given('the library "/acme/docs" was added with an access token')
def step_add_token(context: Context) -> None:
    context.github.opens[PASTED] = {context.github.repositories["acme/docs"].id}
    _add(context, "acme/docs", {"kind": "token", "token": PASTED})
    assert context.response.status_code == HTTPStatus.CREATED, context.response.text
    assert wait_for_job(context, context.response.json()["job_id"])["state"] == "succeeded"
    step_read_with(context, "token")


@when('an instance admin switches "/acme/docs" to the GitHub App')
def step_switch(context: Context) -> None:
    context.response = context.client.put(
        f"/api/v1/libraries{LIBRARY}/credential", json={"credential": APP}
    )
    assert context.response.status_code == HTTPStatus.OK, context.response.text


@then('the library "/acme/docs" is read with the "{kind}"')
def step_read_with(context: Context, kind: str) -> None:
    access = context.client.get(f"/api/v1/libraries{LIBRARY}/access")
    assert access.json() == {"private": True, "credential": kind}, access.text


@then("its access token is no longer stored")
def step_token_gone(context: Context) -> None:
    context.github.opens.pop(PASTED)  # only the app's own tokens open it now
    synced = context.client.post(f"/api/v1/libraries{LIBRARY}/sync")
    assert synced.status_code == HTTPStatus.OK, synced.text
