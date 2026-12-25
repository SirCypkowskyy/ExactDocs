"""Steps for the release check (#736), over the REST API the web UI's banner reads.

The release source is a stand-in on loopback that answers as PyPI's JSON API does and records
every request; CI never asks PyPI. The proxy scenario reaches it as ``releases.example.test``, a
name that resolves nowhere, so the check can only succeed through the stand-in forward proxy.
The running version is set on the check, as a build would set it.
"""

import json
import logging
import tempfile
import threading
import time
from contextlib import ExitStack
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx2
from behave import given, then, when
from behave.runner import Context
from fastapi.testclient import TestClient
from pydantic import SecretStr

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.serving.release_check._check import logger as release_logger
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.constants import SESSION_COOKIE
from exactdocs.identity.dtos import CreateFirstAdminCommand
from forward_proxy import forward_proxy

ROUTE = "/api/v1/instance/release-check"
BEHIND = "releases.example.test"
"""The stand-in source's name behind the proxy (``.test``: no DNS answers for it)."""
OPERATOR = ("ada", "correct horse battery staple")
PERSON = ("bob", "bob's long passphrase")
GENERIC_HEADERS = {"host", "accept", "accept-encoding", "connection", "user-agent"}
"""What an ``httpx`` request carries on its own; anything more would say something."""


def _source(stack: ExitStack, latest: str) -> tuple[str, list[dict[str, str]]]:
    """Serve PyPI's answer for the package on loopback until the scenario ends.

    Args:
        stack: Closes the server.
        latest: The version ``info.version`` names.

    Returns:
        The URL of the package's JSON, and the headers of every request it received.
    """
    seen: list[dict[str, str]] = []
    body = json.dumps({"info": {"version": latest}}).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            seen.append({k.lower(): v for k, v in self.headers.items()})
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.server_close)
    stack.callback(server.shutdown)
    return f"http://127.0.0.1:{server.server_address[1]}/pypi/exactdocs/json", seen


def _instance(context: Context, **settings: Any) -> None:
    context.stack = ExitStack()
    context.add_cleanup(context.stack.close)
    data_dir = Path(context.stack.enter_context(tempfile.TemporaryDirectory(prefix="exactdocs-")))
    context.settings = Settings(data_dir=data_dir, no_proxy="", **settings)
    context.source_url = None


def _start(context: Context) -> TestClient:
    """Start the server (once): the release check runs in its background from then on.

    Args:
        context: The scenario.

    Returns:
        The client.
    """
    if getattr(context, "client", None) is not None:
        return context.client
    container = Container.build(context.settings)
    check = replace(container.release_check, running="0.11.0", source=context.source_url)
    context.container = replace(container, release_check=check)
    context.client = context.stack.enter_context(
        TestClient(create_app(context.container), base_url="http://localhost")
    )
    context.client.portal.call(
        context.container.identity.create_first_admin,
        CreateFirstAdminCommand(username=OPERATOR[0], password=SecretStr(OPERATOR[1])),
    )
    return context.client


def _send(
    context: Context, method: str, who: tuple[str, str], path: str = ROUTE, json: Any = None
) -> httpx2.Response:
    """Send a request as a freshly signed-in account, carrying its session cookie alone.

    Args:
        context: The scenario.
        method: The method.
        who: The account's user name and password.
        path: The route.
        json: The body.

    Returns:
        The response.
    """
    client = _start(context)
    signed_in = client.post("/api/v1/session", json={"username": who[0], "password": who[1]})
    assert signed_in.status_code == HTTPStatus.CREATED, signed_in.text
    session = signed_in.cookies[SESSION_COOKIE]
    client.cookies.clear()
    request = client.build_request(method, path, json=json)
    request.headers["cookie"] = f"{SESSION_COOKIE}={session}"
    response = client.send(request)
    client.cookies.clear()
    return response


def _checked(context: Context) -> None:
    """Wait for the background check's first request to be answered and kept.

    Args:
        context: The scenario.
    """
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        report = _send(context, "GET", OPERATOR).json()
        if report["checked_at"] is not None:
            context.report = report
            return
        time.sleep(0.05)
    never = "the release check never ran"
    raise AssertionError(never)


@given("the update check is switched on")
def step_switched_on(context: Context) -> None:
    _instance(context, update_check=True)


@given("a new instance with default settings")
def step_defaults(context: Context) -> None:
    _instance(context)


@given("the update check is switched off in the configuration")
def step_switched_off(context: Context) -> None:
    _instance(context, update_check=False)


@given("the update check is switched on and an outbound HTTPS proxy is configured")
def step_switched_on_behind_proxy(context: Context) -> None:
    context.behind_proxy = True
    _instance(context, update_check=True)


@given("the server runs 0.11.0 and 0.12.0 is the latest release")
def step_latest(context: Context) -> None:
    context.source_url, context.seen = _source(context.stack, "0.12.0")
    if getattr(context, "behind_proxy", False):
        port = int(context.source_url.split(":")[2].split("/")[0])
        context.proxy = context.stack.enter_context(
            forward_proxy({f"{BEHIND}:80": ("127.0.0.1", port)})
        )
        context.source_url = f"http://{BEHIND}/pypi/exactdocs/json"
        # The stand-in source is plain http: the proxy of both schemes is the one configured.
        proxy = SecretStr(context.proxy.url)
        context.settings = context.settings.model_copy(
            update={"https_proxy": proxy, "http_proxy": proxy}
        )


@given("the release source cannot be reached")
def step_unreachable(context: Context) -> None:
    context.seen = []
    context.source_url = "http://127.0.0.1:9/pypi/exactdocs/json"  # discard: nothing listens
    context.records = []
    handler = logging.Handler()
    handler.emit = context.records.append
    release_logger.addHandler(handler)
    context.add_cleanup(release_logger.removeHandler, handler)


@when("an operator opens the web UI")
def step_operator_opens(context: Context) -> None:
    _checked(context)


@when("an account that is not an operator opens the web UI")
def step_person_opens(context: Context) -> None:
    _checked(context)
    body = {"username": PERSON[0], "password": PERSON[1]}
    created = _send(context, "POST", OPERATOR, "/api/v1/users", json=body)
    assert created.status_code == HTTPStatus.CREATED, created.text
    context.response = _send(context, "GET", PERSON)


@when("the server runs")
def step_server_runs(context: Context) -> None:
    _start(context)
    context.client.portal.call(context.container.release_check.once)


@when("the check runs")
def step_check_runs(context: Context) -> None:
    _checked(context)


@when("an operator switches the check on in the web UI")
def step_switch_on(context: Context) -> None:
    context.response = _send(context, "PUT", OPERATOR, json={"enabled": True})
    if context.response.status_code == HTTPStatus.OK:
        context.report = context.response.json()


@then("the operator is told that 0.12.0 is out, with its release notes")
def step_told(context: Context) -> None:
    report = context.report
    assert report["enabled"] is True, report
    assert report["running"] == "0.11.0", report
    assert report["latest"] == "0.12.0", report
    assert report["update_available"] is True, report
    assert report["release_notes"].endswith("/releases/tag/v0.12.0"), report


@then("the request for it carried nothing but a generic user agent")
def step_generic(context: Context) -> None:
    assert len(context.seen) == 1, context.seen
    headers = context.seen[0]
    assert set(headers) <= GENERIC_HEADERS, headers
    assert headers["user-agent"] == "ExactDocs/0.11.0", headers


@then("it is refused the release check")
def step_refused(context: Context) -> None:
    assert context.response.status_code == HTTPStatus.FORBIDDEN, context.response.text
    assert "0.12.0" not in context.response.text


@then("it never asks for the latest release, and the operator is told of no release")
def step_never_asks(context: Context) -> None:
    _start(context)
    context.client.portal.call(context.container.release_check.once)
    assert context.seen == [], context.seen
    report = _send(context, "GET", OPERATOR).json()
    assert report["enabled"] is False, report
    assert report["latest"] is None, report
    assert report["update_available"] is False, report
    assert report["checked_at"] is None, report


@then("the switch is refused, naming the configuration")
def step_switch_refused(context: Context) -> None:
    assert context.response.status_code == HTTPStatus.CONFLICT, context.response.text
    body = context.response.json()
    assert body["error"] == "release_check_configured", body
    assert "EXACTDOCS_UPDATE_CHECK" in body["detail"], body


@then("its request goes through that proxy")
def step_through_proxy(context: Context) -> None:
    assert context.proxy.hosts() == {f"{BEHIND}:80"}, context.proxy.seen
    assert len(context.seen) == 1, context.seen


@then(
    "the server keeps serving, logs it once at a low level, and the operator is told of no release"
)
def step_failed(context: Context) -> None:
    health = context.client.get("/healthz")
    assert health.status_code == HTTPStatus.OK, health.text
    asked = [r for r in context.records if "could not ask" in r.getMessage()]
    assert len(asked) == 1, [r.getMessage() for r in context.records]
    assert asked[0].levelno <= logging.INFO, asked[0].levelname
    report = context.report
    assert report["latest"] is None, report
    assert report["update_available"] is False, report
