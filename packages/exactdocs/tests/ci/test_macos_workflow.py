"""#783: the default pytest suite also runs on macOS, outside the pull-request checks.

It runs nightly on develop and on demand, and a failed nightly run opens or updates an issue.
"""

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "macos.yml"


def _workflow() -> dict[Any, Any]:
    return yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))


def _job(name: str = "pytest") -> dict[str, Any]:
    return _workflow()["jobs"][name]


def test_macos_pytest_runs_nightly_and_on_demand() -> None:
    workflow = _workflow()
    triggers = workflow[True]

    # A manual run on main must not cancel the nightly run testing develop.
    assert "github.event_name" in workflow["concurrency"]["group"]

    assert set(triggers) == {"schedule", "workflow_dispatch"}
    assert len(triggers["schedule"]) == 1
    assert re.fullmatch(r"\d+ \d+ \* \* \*", triggers["schedule"][0]["cron"])
    assert "pull_request" not in triggers
    assert "push" not in triggers


def test_macos_pytest_uses_a_hosted_runner_and_uv_python() -> None:
    job = _job()
    steps = job["steps"]

    assert job["runs-on"] == "macos-15"
    assert job["timeout-minutes"] >= 45
    assert job["env"]["UV_PYTHON_PREFERENCE"] == "only-managed"
    assert steps[0]["uses"].startswith("actions/checkout@")
    assert steps[0]["with"]["persist-credentials"] is False
    # A schedule runs main's copy of the workflow: its checkout must still test develop.
    assert "'develop'" in steps[0]["with"]["ref"]
    assert steps[1]["uses"].startswith("astral-sh/setup-uv@")
    assert steps[2]["run"] == "uv python install 3.14"
    assert steps[3]["run"] == "uv sync --locked --python 3.14"
    assert steps[4]["run"] == "uv run pytest"


def test_macos_workflow_has_read_only_permissions_and_pinned_actions() -> None:
    workflow = _workflow()

    assert workflow["permissions"] == {"contents": "read"}
    for step in _job()["steps"]:
        action = step.get("uses")
        if action is not None:
            assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", action), action


def test_a_failed_nightly_run_opens_or_updates_an_issue() -> None:
    job = _job("report")
    (step,) = job["steps"]

    assert job["needs"] == "pytest"
    assert job["if"] == "${{ failure() && github.event_name == 'schedule' }}"
    assert job["runs-on"] == "ubuntu-24.04"
    assert job["permissions"] == {"issues": "write"}
    assert "gh issue comment" in step["run"]
    assert "gh issue create" in step["run"]
    # Only fixed values reach the shell, through the environment.
    assert "${{" not in step["run"]
