"""Steps for the request ID (#1118): in the answer's header and error, and in the server's log."""

import logging
import time
from contextlib import ExitStack
from unittest.mock import patch

from behave import given, then, when
from behave.runner import Context

from exactdocs.catalog.adapters.driven.sqlite import SqliteLibraryRepository
from exactdocs.identity.constants import SESSION_COOKIE
from steps.http_steps import DEMO_COOKIE

LOG_SECONDS = 5


class _Lines(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


@given("reading a library fails unexpectedly")
def step_broken(context: Context) -> None:
    stack = ExitStack()
    context.add_cleanup(stack.close)
    broken = RuntimeError("the disk is on fire")
    stack.enter_context(patch.object(SqliteLibraryRepository, "get", side_effect=broken))
    handler = _Lines()
    server_log = logging.getLogger("uvicorn.error")
    server_log.addHandler(handler)
    stack.callback(server_log.removeHandler, handler)
    context.server_log = handler.lines


@given("I am signed in to the served instance")
def step_signed_in(context: Context) -> None:
    context.client.cookies.set(SESSION_COOKIE, DEMO_COOKIE)


@when('I send the request ID "{sent}" and request the library "{library_id}"')
def step_get_with_id(context: Context, sent: str, library_id: str) -> None:
    context.response = context.client.get(
        f"/api/v1/libraries{library_id}", headers={"X-Request-Id": sent}
    )


@then('the answer has a request ID other than "{sent}"')
def step_has_id(context: Context, sent: str) -> None:
    assert context.response.headers["X-Request-Id"] not in {"", sent}


@then("the error repeats the request ID")
def step_error_id(context: Context) -> None:
    assert context.response.json()["request_id"] == context.response.headers["X-Request-Id"]


@then("the log entry with the traceback has the request ID")
def step_logged(context: Context) -> None:
    # The server logs the error after it answered.
    deadline = time.monotonic() + LOG_SECONDS
    while not context.server_log and time.monotonic() < deadline:
        time.sleep(0.05)
    (entry,) = context.server_log
    assert "the disk is on fire" in entry
    assert context.response.headers["X-Request-Id"] in entry
