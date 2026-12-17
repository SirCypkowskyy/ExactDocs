"""#783: the default pytest suite also runs on macOS, including changes to the workflow.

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

    assert set(triggers) == {"schedule", "workflow_dispatch", "pull_request"}
    assert len(triggers["schedule"]) == 1
    assert re.fullmatch(r"\d+ \d+ \* \* \*", triggers["schedule"][0]["cron"])
    assert triggers["pull_request"] == {"paths": [".github/workflows/macos.yml"]}


def test_macos_pytest_uses_a_hosted_runner_and_uv_python() -> None:
    job = _job()
    steps = job["steps"]

    assert job["runs-on"] == "macos-15"
    assert job["timeout-minutes"] >= 45
    assert job["env"]["UV_PYTHON_PREFERENCE"] == "only-managed"
    actions = {step["uses"].split("@")[0]: step for step in steps if "uses" in step}
    checkout = actions["actions/checkout"]["with"]
    assert checkout["persist-credentials"] is False
    assert "github.event_name == 'schedule' && 'develop'" in checkout["ref"]
    commands = [step["run"] for step in steps if "run" in step]
    assert steps.index(actions["astral-sh/setup-uv"]) < next(
        i for i, step in enumerate(steps) if step.get("run") == "uv sync --locked"
    )
    assert commands[-1] == "uv run pytest"
    assert all("uv python install" not in command for command in commands)


def test_only_the_report_can_write_and_no_job_uses_secrets() -> None:
    workflow = _workflow()

    assert workflow["permissions"] == {"contents": "read"}
    assert "secrets." not in WORKFLOW_PATH.read_text(encoding="utf-8").lower()
    for name, job in workflow["jobs"].items():
        if name != "report":
            assert job.get("permissions", workflow["permissions"]) == {"contents": "read"}


def test_a_failed_nightly_run_opens_or_updates_an_issue() -> None:
    job = _job("report")
    (step,) = job["steps"]

    assert "uses" not in step
    assert job["needs"] == "pytest"
    assert (
        job["if"]
        == "${{ always() && github.event_name == 'schedule' && needs.pytest.result != 'success' }}"
    )
    assert job["runs-on"] == "ubuntu-24.04"
    assert job["permissions"] == {"issues": "write"}
    assert "gh issue comment" in step["run"]
    assert "gh issue create" in step["run"]
    # Only fixed values reach the shell, through the environment.
    assert "${{" not in step["run"]
