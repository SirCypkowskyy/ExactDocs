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
from fake_github_app import fake_github_app
from steps.http_steps import DEMO_COOKIE, store_demo_catalog
from steps.import_steps import wait_for_job

LIBRARY = "/acme/docs"
BRANCH = "next"
BOB_PHRASE = "bob's long passphrase"
APP = {"kind": "github_app"}


@given('the instance is configured with a GitHub App installed on "acme/docs"')
def step_configured(context: Context) -> None:
    stack = ExitStack()
    context.add_cleanup(stack.close)
    root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="exactdocs-github-")))
    context.github = stack.enter_context(fake_github_app(context.fixture_repo.path, root))
    data = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="exactdocs-")))
    settings = Settings(data_dir=data, github_app=GitHubAppSettings(**context.github.settings()))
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


def _add(context: Context, name: str) -> None:
    context.response = context.client.post(
        "/api/v1/libraries",
        json={
            "url": context.github.clone_url(name),
            "ref": BRANCH,
            "include_paths": ["docs/"],
            "credential": APP,
        },
    )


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
    assert access.json() == {"private": True}, access.text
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


@when('an instance admin checks "acme/secret" with the credential kind "github_app"')
def step_check(context: Context) -> None:
    context.response = context.client.post(
        "/api/v1/repositories/check",
        json={"url": context.github.clone_url("acme/secret"), "credential": APP},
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


@then('the sync fails with "{code}"')
def step_sync_fails(context: Context, code: str) -> None:
    assert context.response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, context.response.text
    assert context.response.json()["error"] == code, context.response.text


@then('the versions of "/acme/docs" already imported are still served')
def step_still_served(context: Context) -> None:
    articles = context.client.get(f"/api/v1/libraries{LIBRARY}/articles", params={"ref": BRANCH})
    assert articles.json()["articles"], articles.text
