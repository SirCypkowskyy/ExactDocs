"""Steps for connecting a GitHub App in the web UI, over the API the page uses."""

import json
from http import HTTPStatus
from urllib.parse import parse_qs, urlsplit

from behave import given, then, when
from behave.runner import Context

from fake_github_app import APP_OWNER, CLIENT_ID
from steps.github_app_steps import LIBRARY, start_instance, step_add

PATH = "/api/v1/github-apps"
RETURN = "http://localhost/github-app"


@given("an instance without a GitHub App")
def step_without(context: Context) -> None:
    start_instance(context, configured=False)


@when("an instance admin starts to create a GitHub App and confirms it on GitHub")
def step_create(context: Context) -> None:
    _create(context, APP_OWNER)


def _create(context: Context, owner: str) -> None:
    body = {"return_url": RETURN, "base_url": context.github.url, "account": owner}
    started = context.client.post(f"{PATH}/setups", json=body)
    assert started.status_code == HTTPStatus.CREATED, started.text
    state = parse_qs(urlsplit(started.json()["action"]).query)["state"][0]
    back = context.github.create(json.dumps(started.json()["manifest"]), state, owner)
    assert back.startswith(RETURN), back
    context.answer = {name: found[0] for name, found in parse_qs(urlsplit(back).query).items()}


@when("the browser comes back with GitHub's answer")
def step_come_back(context: Context) -> None:
    context.response = context.client.post(f"{PATH}/setups/finish", json=context.answer)


@given("an instance admin created a GitHub App")
def step_created(context: Context) -> None:
    step_create(context)
    step_come_back(context)
    step_connected(context)


@given("the app was deleted on GitHub")
def step_deleted(context: Context) -> None:
    context.github.deleted = True


@then("the app is connected without a restart")
def step_connected(context: Context) -> None:
    assert context.response.status_code == HTTPStatus.OK, context.response.text
    (app,) = context.client.get(PATH).json()["apps"]
    assert (app["origin"], app["client_id"]) == ("web_ui", CLIENT_ID), app
    assert (app["base_url"], app["page"]) == (context.github.url, context.github.page), app


@then("the app only reads contents, is not public and receives no events")
def step_manifest(context: Context) -> None:
    manifest = context.github.manifests[-1]
    assert manifest["default_permissions"] == {"contents": "read"}, manifest
    assert (manifest["public"], manifest["default_events"]) == (False, []), manifest


@then('an instance admin can add "acme/docs" with it')
def step_can_add(context: Context) -> None:
    step_add(context)


def _connect(context: Context, client_id: str) -> None:
    body = {
        "client_id": client_id,
        "private_key": context.github.pem,
        "base_url": context.github.url,
    }
    context.response = context.client.put(PATH, json=body)


@when("an instance admin enters the app's client ID and private key")
def step_enter(context: Context) -> None:
    _connect(context, CLIENT_ID)


@when("an instance admin enters another app's client ID with that private key")
def step_enter_wrong(context: Context) -> None:
    _connect(context, "Iv23another")


@then("the key was tried on GitHub")
def step_tried(context: Context) -> None:
    assert context.github.calls, "GitHub was not asked"


@then("neither the answer nor the database shows the key")
def step_key_hidden(context: Context) -> None:
    line = context.github.pem.splitlines()[5]
    assert line not in context.response.text
    stored = b"".join(p.read_bytes() for p in context.data_dir.rglob("*.*db*"))
    assert stored, "the database was not found"
    assert line.encode() not in stored


@then("no app is connected")
def step_none(context: Context) -> None:
    apps = context.client.get(PATH).json()["apps"]
    assert apps == [], apps


@when("the browser opens the return address with a code and a state this session did not start")
def step_unasked(context: Context) -> None:
    context.github.codes.add("planted")
    context.answer = {"code": "planted", "state": "guessed"}
    step_come_back(context)


@when("an instance admin removes the app that reads {count:d} library")
def step_remove(context: Context, count: int) -> None:
    (app,) = context.client.get(PATH).json()["apps"]
    assert app["libraries"] == count, app
    _remove(context, CLIENT_ID)


def _remove(context: Context, client_id: str) -> None:
    removed = context.client.delete(f"{PATH}/{client_id}")
    assert removed.status_code == HTTPStatus.NO_CONTENT, removed.text


@when('the library "/acme/docs" is synced')
def step_sync_library(context: Context) -> None:
    context.response = context.client.post(f"/api/v1/libraries{LIBRARY}/sync")


@then("the request is refused because the configuration sets the app")
def step_read_only(context: Context) -> None:
    assert context.response.status_code == HTTPStatus.CONFLICT, context.response.text
    assert context.response.json()["error"] == "github_app_read_only", context.response.text


@then("the answer is that a new app is needed")
def step_needs_one(context: Context) -> None:
    found = context.response.json()
    assert (found["installed"], found["app"], found["lost"]) == (False, None, None), found


@when('an instance admin creates a GitHub App for "{owner}" and installs it on "{name}"')
def step_create_for(context: Context, owner: str, name: str) -> None:
    _create(context, owner)
    step_come_back(context)
    assert context.response.status_code == HTTPStatus.OK, context.response.text
    apps = {app["owner"]: app["client_id"] for app in context.response.json()["apps"]}
    assert sorted(apps) == [APP_OWNER, owner], apps
    context.github.install(name, installation=9, app=apps[owner])


@when('an instance admin removes the app of "{owner}"')
def step_remove_of(context: Context, owner: str) -> None:
    apps = context.client.get(PATH).json()["apps"]
    _remove(context, next(app["client_id"] for app in apps if app["owner"] == owner))


@then('the library "/acme/docs" still syncs')
def step_still_syncs(context: Context) -> None:
    synced = context.client.post(f"/api/v1/libraries{LIBRARY}/sync")
    assert synced.is_success, synced.text
