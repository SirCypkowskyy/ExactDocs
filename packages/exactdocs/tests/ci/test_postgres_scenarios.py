"""#860: a change under ``packages/`` runs the twelve PostgreSQL scenarios, and none may be skipped.

ci.yml's job ``postgres`` starts ParadeDB as integration.yml does, decides from the diff whether
to run, and counts behave's reports with ``deploy/postgres_scenarios.py``. See
docs/decisions/postgres-on-prs.md.
"""

import importlib.util
import os
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = ROOT / ".github" / "workflows"
ZEROS = "0" * 40
"""A well-formed commit ID no repository holds."""


def _script() -> ModuleType:
    """``deploy/postgres_scenarios.py``, loaded by its path (a standalone script, not a package)."""
    path = ROOT / "deploy/postgres_scenarios.py"
    spec = importlib.util.spec_from_file_location("postgres_scenarios", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scenarios = _script()
JOBS: dict[str, Any] = yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))["jobs"]
JOB: dict[str, Any] = JOBS["postgres"]
STEPS: list[dict[str, Any]] = JOB["steps"]
SCOPE = next(step for step in STEPS if step.get("id") == "scope")
IN_SCOPE = "steps.scope.outputs.run == 'true'"


def _selected(feature: Path) -> int:
    """The scenarios of a ``@postgres`` feature file that ``not @pgbouncer`` leaves in."""
    lines = [line.strip() for line in feature.read_text(encoding="utf-8").splitlines()]
    assert {"@integration", "@postgres"} <= set(lines[0].split()), feature.name
    return sum(
        line.startswith("Scenario") and "@pgbouncer" not in lines[at - 1]
        for at, line in enumerate(lines)
    )


def test_the_script_counts_the_scenarios_the_feature_files_hold() -> None:
    counted = {
        name: _selected(ROOT / scenarios.FEATURES / f"{name}.feature")
        for name in scenarios.EXPECTED
    }

    assert counted == scenarios.EXPECTED


def test_the_script_prints_the_feature_files(capsys: pytest.CaptureFixture[str]) -> None:
    assert scenarios.main([]) == 0

    printed = capsys.readouterr().out.split()
    assert [Path(path).stem for path in printed] == list(scenarios.EXPECTED)
    assert all((ROOT / path).is_file() for path in printed)


def _reports(directory: Path, **changed: list[str]) -> Path:
    """behave's JUnit reports of a run where everything passed, but for ``changed``."""
    statuses = {name: ["passed"] * count for name, count in scenarios.EXPECTED.items()} | changed
    for name, cases in statuses.items():
        body = "".join(f'<testcase classname="{name}" name="s" status="{s}"/>' for s in cases)
        (directory / f"TESTS-{name}.xml").write_text(
            f'<testsuite name="{name}">{body}</testsuite>', encoding="utf-8"
        )
    return directory


def test_twelve_passed_scenarios_pass_the_check(tmp_path: Path) -> None:
    assert scenarios.main(["--check", str(_reports(tmp_path))]) == 0


@pytest.mark.parametrize(
    "changed",
    [
        {"pgvector": ["passed", "skipped"]},
        {"postgres": ["passed"] * 6 + ["failed"]},
        {"postgres": ["passed"] * 6},  # the pg_search scenario left out
        {"pooler": ["passed", "passed"]},  # the @pgbouncer scenario, or one nobody counted
        {"move_to_postgresql": []},
    ],
    ids=["skipped", "failed", "missing", "one more", "none ran"],
)
def test_a_skipped_failed_missing_or_uncounted_scenario_fails_the_check(
    tmp_path: Path, changed: dict[str, list[str]], capsys: pytest.CaptureFixture[str]
) -> None:
    assert scenarios.main(["--check", str(_reports(tmp_path, **changed))]) == 1
    assert f"::error::{next(iter(changed))}.feature" in capsys.readouterr().out


def test_a_feature_file_without_a_report_fails_the_check(tmp_path: Path) -> None:
    (_reports(tmp_path) / "TESTS-pgvector.xml").unlink()

    assert scenarios.problems(tmp_path) == [
        f"pgvector.feature: no report {tmp_path / 'TESTS-pgvector.xml'}"
    ]


def test_the_job_starts_the_postgresql_of_the_integration_workflow() -> None:
    integration = yaml.safe_load((WORKFLOWS / "integration.yml").read_text(encoding="utf-8"))

    assert JOB["services"] == {"postgres": integration["jobs"]["python"]["services"]["postgres"]}
    assert "@sha256:" in JOB["services"]["postgres"]["image"]


def test_the_required_check_waits_for_the_job() -> None:
    assert "postgres" in JOBS["python"]["needs"]
    assert "if" not in JOB  # a skipped job would fail the required check: the steps decide


def test_the_scenarios_run_with_the_server_required_and_are_counted() -> None:
    behave = next(step for step in STEPS if "behave" in step.get("run", ""))

    assert behave["env"]["EXACTDOCS_INTEGRATION"] == "1"
    assert behave["env"]["EXACTDOCS_REQUIRE_POSTGRES"] == "1"
    assert behave["env"]["EXACTDOCS_TEST_PG_SEARCH"] == "1"
    assert "--tags='@postgres and not @pgbouncer'" in behave["run"]
    assert behave["run"].rstrip().endswith("postgres_scenarios.py --check reports/behave")


def test_only_the_diff_decides_whether_the_steps_run() -> None:
    after = STEPS[STEPS.index(SCOPE) + 1 :]

    assert STEPS.index(SCOPE) == 1  # right after the checkout
    assert after
    assert all(IN_SCOPE in step["if"] for step in after)


def _git(repo: Path, *args: str) -> str:
    env = os.environ | {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    done = subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)
    return done.stdout.decode().strip()


def _base(repo: Path) -> str:
    """A repository with one commit: a package file, another one and a docs page."""
    _git(repo, "init", "--quiet")
    for path in ("packages/a/kept.py", "packages/a/gone.py", "docs/page.md"):
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(f"{path}\n" * 20, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "--quiet", "-m", "base")
    return _git(repo, "rev-parse", "HEAD")


def _decision(repo: Path, base: str) -> str:
    """Run the workflow's own step on the repository's HEAD."""
    output = repo / "github-output"
    output.unlink(missing_ok=True)
    env = os.environ | {"BASE_SHA": base, "GITHUB_OUTPUT": str(output)}
    subprocess.run(["bash", "-eo", "pipefail", "-c", SCOPE["run"]], cwd=repo, env=env, check=True)
    return output.read_text(encoding="utf-8").strip()


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (["commit", "--allow-empty"], "run=false"),
        (["mv", "docs/page.md", "docs/other.md"], "run=false"),
        (["mv", "docs/page.md", "packages/a/page.md"], "run=true"),  # a rename into packages/
        (["mv", "packages/a/gone.py", "docs/gone.py"], "run=true"),  # a rename out of it
        (["mv", "packages/a/gone.py", "packages/a/moved.py"], "run=true"),
        (["rm", "packages/a/gone.py"], "run=true"),
    ],
    ids=["nothing", "docs only", "renamed in", "renamed out", "renamed inside", "removed"],
)
def test_a_change_under_packages_runs_the_scenarios(
    tmp_path: Path, change: list[str], expected: str
) -> None:
    base = _base(tmp_path)
    if change[0] != "commit":
        _git(tmp_path, *change)
    _git(tmp_path, "commit", "--quiet", "--allow-empty", "-am", "change")

    assert _decision(tmp_path, base) == expected


@pytest.mark.parametrize(
    "path", ["packages/a/new.py", "packages/a/kept.py"], ids=["added", "edited"]
)
def test_an_added_or_edited_file_under_packages_runs_the_scenarios(
    tmp_path: Path, path: str
) -> None:
    base = _base(tmp_path)
    (tmp_path / path).write_text("new\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "--quiet", "-m", "change")

    assert _decision(tmp_path, base) == "run=true"


def test_only_a_pull_request_has_a_base_so_a_push_always_runs_the_scenarios() -> None:
    # No `github.event.before`: the run of an earlier push may have been cancelled, and a diff
    # against the commit before would then miss what that push changed. Without a base the step
    # says "run" (the case "none" below).
    assert SCOPE["env"] == {"BASE_SHA": "${{ github.event.pull_request.base.sha }}"}
    assert "github." not in SCOPE["run"]


@pytest.mark.parametrize(
    "base", ["", ZEROS, "a" * 40, "main"], ids=["none", "zeros", "unknown", "a name"]
)
def test_an_uncertain_diff_runs_the_scenarios(tmp_path: Path, base: str) -> None:
    _base(tmp_path)  # nothing changed since: only the base is in doubt

    assert _decision(tmp_path, base) == "run=true"
