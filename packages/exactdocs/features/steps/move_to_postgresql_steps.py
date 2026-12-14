"""Steps for ``exactdocs move-to-postgresql``: a SQLite instance moves into PostgreSQL (#698).

The SQLite instance and, after the move, the PostgreSQL one are served in this process, one after
the other (one job worker per process). The command runs as the operator would run it, through
the CLI, with the SQLite instance stopped.
"""

import io
import os
import tempfile
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from http import HTTPStatus
from pathlib import Path
from unittest.mock import patch

from behave import given, then, when
from behave.runner import Context
from fastapi.testclient import TestClient
from pydantic import SecretStr

from databases import postgres_database
from exactdocs.bootstrap.cli.main import main as cli
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from steps.import_steps import wait_for_job
from steps.postgres_steps import query_as, serve, signed_in

CREDENTIALS = {"username": "admin", "password": "a long enough test password"}
PUBLIC = "/fixture/public-docs"
"""The public library, imported over plain HTTP under an ID of its own."""
PRIVATE = "/fixture/docs-repo"
"""The private library: the same repository behind a server that asks for a token."""
REF = "v1.3.0"
QUERIES = ("snake_case", "connection_pool", "rotating tokens", "--dry-run")
"""Queries whose top section the ranking suite pins on every engine (expected-queries.yaml)."""


def _scratch(context: Context, prefix: str) -> Path:
    stack = ExitStack()
    context.add_cleanup(stack.close)
    return Path(stack.enter_context(tempfile.TemporaryDirectory(prefix=prefix)))


def _serve(context: Context, settings: Settings) -> TestClient:
    """Serve an instance in this process until ``context.stop_serving()`` or the scenario's end."""
    stack = ExitStack()
    context.add_cleanup(stack.close)
    context.stop_serving = stack.close
    return stack.enter_context(
        TestClient(create_app(Container.build(settings)), base_url="http://localhost")
    )


def _sign_in(client: TestClient) -> None:
    response = client.post("/api/v1/session", json=CREDENTIALS)
    assert response.status_code == HTTPStatus.CREATED, response.text


def _add(context: Context, client: TestClient, body: dict[str, object]) -> None:
    response = client.post(
        "/api/v1/libraries", json={**body, "ref": REF, "include_paths": ["docs/"]}
    )
    assert response.status_code == HTTPStatus.CREATED, response.text
    context.client = client  # wait_for_job polls context.client
    job = wait_for_job(context, response.json()["job_id"])
    assert job["state"] == "succeeded", job


def _top_chunks(client: TestClient) -> dict[tuple[str, str], tuple[str, str]]:
    """Each library's top chunk (its ID and whole text) for each query."""
    found = {}
    for library in (PUBLIC, PRIVATE):
        for query in QUERIES:
            response = client.get(
                f"/api/v1/libraries{library}/search", params={"q": query, "ref": REF}
            )
            assert response.status_code == HTTPStatus.OK, response.text
            results = response.json()["results"]
            assert results, (library, query)
            chunk = client.get(f"/api/v1/chunks/{results[0]['chunk_id']}")
            assert chunk.status_code == HTTPStatus.OK, chunk.text
            # The snippet is each engine's own cut of the text: the chunk itself is compared.
            found[library, query] = (results[0]["chunk_id"], chunk.json()["content"])
    return found


def _jobs(client: TestClient) -> dict[str, list[tuple[str, str]]]:
    jobs = {}
    for library in (PUBLIC, PRIVATE):
        response = client.get(f"/api/v1/libraries{library}/jobs")
        assert response.status_code == HTTPStatus.OK, response.text
        jobs[library] = sorted((job["id"], job["state"]) for job in response.json()["jobs"])
    return jobs


def _bearer(client: TestClient, token: str, path: str) -> int:
    request = client.build_request("GET", path, headers={"authorization": f"Bearer {token}"})
    request.headers.pop("cookie", None)
    return client.send(request).status_code


def _exactdocs(data_dir: Path, *args: str) -> tuple[int, str]:
    """Run an ``exactdocs`` command in this process, as the operator would in a shell."""
    output = io.StringIO()
    environment = {"EXACTDOCS_DATA_DIR": str(data_dir)}
    with patch.dict(os.environ, environment), redirect_stdout(output), redirect_stderr(output):
        os.environ.pop("EXACTDOCS_DATABASE_URL", None)
        os.environ.pop("EXACTDOCS_SECRET_KEY", None)
        try:
            cli.app(list(args), exit_on_error=False, result_action="return_value")
        except SystemExit as exc:
            if isinstance(exc.code, str):
                output.write(exc.code)
            return (exc.code if isinstance(exc.code, int) else 1), output.getvalue()
    return 0, output.getvalue()


@given(
    "a SQLite instance with two libraries, a local admin, an API token and a repository credential"
)
def step_sqlite_instance(context: Context) -> None:
    # No EXACTDOCS_SECRET_KEY: the instance generates its key into the data directory.
    context.sqlite_dir = _scratch(context, "exactdocs-sqlite-") / "data"
    client = _serve(context, Settings(data_dir=context.sqlite_dir))
    response = client.post("/api/v1/setup", json=CREDENTIALS)
    assert response.status_code == HTTPStatus.CREATED, response.text
    _sign_in(client)
    _add(context, client, {"url": context.fixture_repo.http_url, "library_id": PUBLIC})
    _add(
        context,
        client,
        {
            "url": context.fixture_repo.private_url,
            "credential": {"kind": "token", "token": context.fixture_repo.token},
        },
    )
    created = client.post("/api/v1/tokens", json={"name": "ci"})
    assert created.status_code == HTTPStatus.CREATED, created.text
    context.api_token = created.json()["token"]
    context.top_before = _top_chunks(client)
    context.jobs_before = _jobs(client)
    context.stop_serving()  # every process stopped


@given("an empty PostgreSQL database")
def step_empty_database(context: Context) -> None:
    stack = ExitStack()
    context.add_cleanup(stack.close)
    context.database_url = stack.enter_context(postgres_database()).url


@given("a PostgreSQL database that already holds an ExactDocs instance")
def step_used_database(context: Context) -> None:
    step_empty_database(context)
    with signed_in(serve(context, context.database_url, "existing")) as client:
        client.post("/api/v1/tokens", json={"name": "existing"}).raise_for_status()
    context.before = _snapshot(context.database_url)


def _snapshot(url: str) -> list[tuple[object, ...]]:
    return query_as(
        url,
        "SELECT (SELECT count(*) FROM identity_accounts),"
        " (SELECT count(*) FROM identity_api_tokens), (SELECT count(*) FROM catalog_libraries),"
        " (SELECT version_num FROM alembic_version)",
    )


@when("the operator moves the instance to that database with every process stopped")
def step_move(context: Context) -> None:
    context.move_code, context.move_output = _exactdocs(
        context.sqlite_dir, "move-to-postgresql", context.database_url
    )


@when("starts the server on PostgreSQL with the same secret key")
def step_start_on_postgres(context: Context) -> None:
    assert context.move_code == 0, context.move_output
    key = (context.sqlite_dir / "secret.key").read_text("utf-8").strip()
    settings = Settings(
        data_dir=_scratch(context, "exactdocs-postgres-") / "data",
        database_url=context.database_url,
        secret_key=SecretStr(key),
    )
    context.client = _serve(context, settings)


@then("both libraries answer searches with the same chunks as before, without a re-import")
def step_same_chunks(context: Context) -> None:
    _sign_in(context.client)
    after = _top_chunks(context.client)
    differ = {k: (v, after[k]) for k, v in context.top_before.items() if after[k] != v}
    assert not differ, differ
    assert _jobs(context.client) == context.jobs_before
    assert "exactdocs reindex" not in context.move_output, context.move_output


@then("the admin signs in with the same password")
def step_admin_signs_in(context: Context) -> None:
    # No cookie of its own yet; not entered, so it shares the running app instead of starting it.
    fresh = TestClient(context.client.app, base_url="http://localhost")
    _sign_in(fresh)
    session = fresh.get("/api/v1/session").json()
    assert session["account"]["username"] == CREDENTIALS["username"], session


@then("the API token still works")
def step_token_works(context: Context) -> None:
    assert _bearer(context.client, context.api_token, "/api/v1/libraries") == HTTPStatus.OK
    assert (
        _bearer(context.client, "edk_not-a-token", "/api/v1/libraries") == HTTPStatus.UNAUTHORIZED
    )


@then("the private library syncs with its stored credential")
def step_private_syncs(context: Context) -> None:
    seen = len(context.fixture_repo.private_seen)
    response = context.client.post(f"/api/v1/libraries{PRIVATE}/sync")
    assert response.status_code in {HTTPStatus.OK, HTTPStatus.ACCEPTED}, response.text
    failed = [v for v in response.json()["versions"] if v["status"] == "failed"]
    assert not failed, failed
    assert len(context.fixture_repo.private_seen) > seen, "the private server was not asked"


@then("the move is refused because the database is not empty")
def step_refused(context: Context) -> None:
    assert context.move_code != 0, context.move_output
    assert "not empty" in context.move_output, context.move_output


@then("the PostgreSQL database is left as it was")
def step_left_alone(context: Context) -> None:
    assert _snapshot(context.database_url) == context.before
