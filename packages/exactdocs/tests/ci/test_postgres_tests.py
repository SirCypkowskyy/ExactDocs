"""#986: a change under ``packages/`` runs the pytest integration tests that need only PostgreSQL.

ci.yml's job ``postgres`` runs them after the PostgreSQL scenarios (#860), on the same ParadeDB,
through the pytest plugin ``deploy/postgres_tests.py``. These tests collect the suite with the
job's own arguments in a fresh interpreter, as the job does, and check what the plugin kept and
left out. See docs/decisions/postgres-on-prs.md.
"""

import importlib.util
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

import integration

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = ROOT / ".github" / "workflows"
JOBS: dict[str, Any] = yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))["jobs"]
STEPS: list[dict[str, Any]] = JOBS["postgres"]["steps"]
STEP = next(step for step in STEPS if step.get("name") == "pytest (PostgreSQL integration tests)")
MOVE = "packages/exactdocs/tests/bootstrap/test_move_to_postgres.py"
"""The tests #986 found running in no pull request's CI."""
PROBE = """
import json, os
import pytest

DESELECTED = []

def _row(item):
    return {
        "id": item.nodeid,
        "eval": item.get_closest_marker("eval") is not None,
        "needs": sorted({str(a) for m in item.iter_markers("integration") for a in m.args}),
    }

def pytest_deselected(items):
    DESELECTED.extend(_row(item) for item in items)

@pytest.hookimpl(trylast=True)
def pytest_collection_finish(session):
    with open(os.environ["PROBE_OUT"], "w", encoding="utf-8") as out:
        json.dump({"kept": [_row(i) for i in session.items], "left": DESELECTED}, out)
"""


def _plugin() -> ModuleType:
    """``deploy/postgres_tests.py``, loaded by its path (a pytest plugin outside any package)."""
    path = ROOT / "deploy" / "postgres_tests.py"
    spec = importlib.util.spec_from_file_location("postgres_tests", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


plugin = _plugin()


def _arguments() -> list[str]:
    """What the job's step gives pytest after ``uv run pytest``, but its report."""
    words = shlex.split(STEP["run"])
    assert words[:3] == ["uv", "run", "pytest"], STEP["run"]
    return [word for word in words[3:] if not word.startswith("--junitxml")]


def _run(tmp_path: Path, *args: str, **variables: str) -> subprocess.CompletedProcess[str]:
    """``pytest --collect-only`` with the job's arguments, in a fresh interpreter.

    Only ``variables`` name services: the fast job that runs this test sets every service
    variable, and the job under test sets only its own.

    Returns:
        The finished run.
    """
    (tmp_path / "postgres_probe.py").write_text(PROBE, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("EXACTDOCS_")}
    env |= variables | {
        "PYTHONPATH": os.pathsep.join([STEP["env"]["PYTHONPATH"], str(tmp_path)]),
        "PROBE_OUT": str(tmp_path / "collected.json"),
    }
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"]
    return subprocess.run(
        [*command, "-p", "postgres_probe", *_arguments(), *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


SERVER = {
    "EXACTDOCS_TEST_POSTGRES_URL": "postgresql://exactdocs:unused@127.0.0.1:9/exactdocs",
    "EXACTDOCS_TEST_PG_SEARCH": "1",
}
"""The job's two service variables (an address nothing listens on: collection connects to none)."""


@pytest.fixture(scope="module")
def collected(tmp_path_factory: pytest.TempPathFactory) -> dict[str, list[dict[str, Any]]]:
    """What the job's pytest run keeps and leaves out of the whole suite."""
    tmp_path = tmp_path_factory.mktemp("postgres-tests")
    done = _run(tmp_path, **SERVER)
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    return json.loads((tmp_path / "collected.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("needs", "kept"),
    [
        ({integration.POSTGRES_URL}, True),
        (set(integration.POSTGRES_PG_SEARCH.args), True),
        (set(integration.PGBOUNCER.args), False),
        (set(integration.SUPABASE.args), False),
        (set(integration.QDRANT.args), False),
        (set(), False),  # Docker or the network: no variable says the server is enough
    ],
    ids=["postgres", "pg_search", "pgbouncer", "supabase", "qdrant", "no variable"],
)
def test_the_plugin_keeps_what_needs_only_postgresql(needs: set[str], kept: bool) -> None:
    assert plugin.wanted(needs) is kept


def test_the_job_keeps_every_test_of_the_move_to_postgresql(
    collected: dict[str, list[dict[str, Any]]],
) -> None:
    kept = [row["id"] for row in collected["kept"] if row["id"].startswith(MOVE)]
    left = [row["id"] for row in collected["left"] if row["id"].startswith(MOVE) and row["needs"]]

    assert len(kept) >= 11
    assert left == []  # its other tests need no server and run in the fast jobs


def test_the_job_keeps_only_postgresql_tests_and_leaves_none_out(
    collected: dict[str, list[dict[str, Any]]],
) -> None:
    # Through the real hooks: the tests the conftest marks by their fixture (``on_postgres``)
    # must be marked before the plugin picks, or they would be left out here.
    assert all(row["needs"] and set(row["needs"]) <= plugin.SERVICES for row in collected["kept"])
    assert not any(row["eval"] for row in collected["kept"])
    missed = [
        row["id"]
        for row in collected["left"]
        if row["needs"] and set(row["needs"]) <= plugin.SERVICES and not row["eval"]
    ]
    assert missed == []
    assert any(row["id"].endswith("[postgres]") for row in collected["kept"])  # contract suites
    assert any("EXACTDOCS_TEST_PG_SEARCH" in row["needs"] for row in collected["kept"])


@pytest.mark.parametrize("unset", sorted(SERVER))
def test_the_job_refuses_to_start_without_a_service_variable(tmp_path: Path, unset: str) -> None:
    variables = {name: value for name, value in SERVER.items() if name != unset}

    done = _run(tmp_path, MOVE, **variables)

    assert done.returncode == pytest.ExitCode.USAGE_ERROR
    assert f"postgres_tests: set {unset}" in done.stderr


def test_the_step_runs_with_the_server_required() -> None:
    assert STEP["env"]["EXACTDOCS_REQUIRE_POSTGRES"] == "1"
    assert STEP["env"]["EXACTDOCS_TEST_PG_SEARCH"] == "1"
    assert "job.services.postgres.ports['5432']" in STEP["env"]["EXACTDOCS_TEST_POSTGRES_URL"]
    # No other service: what the plugin keeps must not depend on a variable the job lacks.
    services = {name for name in STEP["env"] if name.startswith("EXACTDOCS_TEST_")}
    assert services == plugin.SERVICES
    assert not any(name.startswith("EXACTDOCS_TEST_") for name in JOBS["postgres"].get("env", {}))
    arguments = ["--integration", "-m", "integration and not eval", "-p", "postgres_tests"]
    assert _arguments() == arguments


def test_the_step_runs_with_the_scenarios_and_reports_to_the_required_check() -> None:
    behave = next(step for step in STEPS if "behave" in step.get("run", ""))

    assert STEPS.index(behave) < STEPS.index(STEP)
    assert "steps.scope.outputs.run == 'true'" in STEP["if"]  # a change under packages/
    assert "!cancelled()" in STEP["if"]  # also after a failed scenario
    assert "postgres" in JOBS["python"]["needs"]
