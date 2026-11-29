"""CI runs on our GCP self-hosted runners, a fork's code never reaches them, and nothing that
publishes (or holds a token that could) runs on them.

See docs/decisions/ci-runners.md and docs/releasing/runners.md.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
GCP = ["self-hosted", "linux", "ARM64", "exactdocs", "gcp"]
"""The one label set of every self-hosted job: ``gcp`` keeps jobs off any other runner."""
GCP_IN_EXPRESSION = "fromJSON('" + str(GCP).replace("'", '"').replace(" ", "") + "')"
NOT_A_FORK = "!github.event.pull_request.head.repo.fork"
HOSTED = "'ubuntu-24.04'"
HOSTED_GATES = {"ci.yml:python"}
"""Gate jobs that only read their ``needs`` and run no repository code: always GitHub-hosted, so
they never wait in the self-hosted queue after the jobs they gate have passed."""
PUBLISHING = {
    "release.yml:meta",
    "release.yml:python",
    "release.yml:pypi-kernel",
    "release.yml:pypi",
    "release.yml:image",
    "release.yml:image-publish",
    "release.yml:github-release",
    "docs.yml:deploy",
    "ghcr-retention.yml:cleanup",
    "ghcr-retention.yml:leftovers",
    "azure-search.yml:contract",
}
"""Jobs that publish, build what is published, or hold a token that could: always on a fresh
GitHub-hosted VM, whatever RUNNER_MODE says (docs/decisions/ci-runners.md "Security")."""
HOSTED_LABELS = {"ubuntu-24.04", "ubuntu-24.04-arm"}
WRITE_SCOPES = {"id-token", "packages", "contents", "pages", "attestations", "deployments"}
PUBLISHING_SECRET = re.compile(
    r"secrets\.\w*(PYPI|NPM|DOCKER|GHCR|REGISTRY|COSIGN|SIGNING|PUBLISH|DEPLOY|RELEASE)",
    re.IGNORECASE,
)


def test_the_gate_jobs_exist() -> None:
    assert {job.id for job in JOBS} >= HOSTED_GATES


def _privileged(job: dict[str, Any], workflow: dict[str, Any]) -> bool:
    """A write scope in the job's permissions (or the workflow's, which a job without its own
    inherits), or a publishing secret anywhere in the job."""
    permissions = job.get("permissions", workflow.get("permissions", {}))
    if isinstance(permissions, str):
        return permissions == "write-all"
    writes = {scope for scope, level in permissions.items() if level == "write"}
    return bool(writes & WRITE_SCOPES) or bool(PUBLISHING_SECRET.search(yaml.safe_dump(job)))


def _jobs() -> list[Any]:
    found = []
    for path in WORKFLOWS:
        workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
        for name, job in workflow["jobs"].items():
            if "runs-on" in job:  # a job that calls a reusable workflow has none
                # PyYAML reads the key `on` as True.
                found.append(pytest.param(job["runs-on"], workflow[True], id=f"{path.name}:{name}"))
                PRIVILEGED[f"{path.name}:{name}"] = _privileged(job, workflow)
    return found


PRIVILEGED: dict[str, bool] = {}
JOBS = _jobs()
RUNS_ON = [pytest.param(job.values[0], id=job.id) for job in JOBS]


@pytest.mark.parametrize("runs_on", RUNS_ON)
def test_every_self_hosted_job_asks_for_the_gcp_runners(runs_on: str | list[str]) -> None:
    if isinstance(runs_on, list):
        assert runs_on == GCP
    else:
        rest = runs_on.replace(GCP_IN_EXPRESSION, "").replace(
            "vars.RUNNER_MODE == 'self-hosted'", ""
        )
        assert "self-hosted" not in rest, runs_on


@pytest.mark.parametrize(("runs_on", "on"), JOBS)
def test_a_pull_request_from_a_fork_gets_a_hosted_runner(
    runs_on: str | list[str], on: dict[str, Any], request: pytest.FixtureRequest
) -> None:
    assert "pull_request_target" not in on
    if request.node.callspec.id in HOSTED_GATES | PUBLISHING:
        test_a_publishing_job_runs_only_on_hosted_runners(runs_on)
        return
    if "pull_request" not in on:
        return
    assert isinstance(runs_on, str), runs_on
    assert NOT_A_FORK in runs_on, runs_on
    assert runs_on.endswith(f"|| {HOSTED} }}}}"), runs_on


def test_the_publishing_jobs_exist() -> None:
    assert {job.id for job in JOBS} >= PUBLISHING


@pytest.mark.parametrize("runs_on", [job for job in RUNS_ON if job.id in PUBLISHING])
def test_a_publishing_job_runs_only_on_hosted_runners(runs_on: str | list[str]) -> None:
    """A plain hosted label, or an expression that can only pick hosted ones."""
    if isinstance(runs_on, str) and runs_on.startswith("${{"):
        assert "self-hosted" not in runs_on, runs_on
        assert "RUNNER_MODE" not in runs_on, runs_on
        assert set(re.findall(r"'([^']+)'", runs_on)) <= HOSTED_LABELS | {"arm64"}, runs_on
    else:
        assert runs_on in HOSTED_LABELS, runs_on


@pytest.mark.parametrize("runs_on", RUNS_ON)
def test_no_job_with_a_publishing_token_or_secret_runs_self_hosted(
    runs_on: str | list[str], request: pytest.FixtureRequest
) -> None:
    job = request.node.callspec.id
    if not PRIVILEGED[job]:
        return
    assert "self-hosted" not in str(runs_on), f"{job} holds a write token or publishing secret"
    assert job in PUBLISHING, (
        f"{job} holds a write token or publishing secret: list it in PUBLISHING"
    )


ON_HOSTED_ONLY = "runner.environment == 'github-hosted'"
SETUP_UV = [
    pytest.param(step.get("with", {}).get("enable-cache"), id=f"{path.name}:{name}")
    for path in WORKFLOWS
    for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items()
    if "self-hosted" in str(job.get("runs-on"))
    for step in job.get("steps", [])
    if step.get("uses", "").startswith("astral-sh/setup-uv@")
]


@pytest.mark.parametrize("enable_cache", SETUP_UV)
def test_setup_uv_restores_no_actions_cache_on_the_gcp_runners(enable_cache: object) -> None:
    """The VMs keep ``~/.cache/uv`` between jobs (the job-started hook prunes it); restoring and
    saving the Actions cache on top took up to 3 minutes and 3.5 GB per job. ``auto`` (unset) is
    off on self-hosted runners too."""
    assert enable_cache in {None, False} or ON_HOSTED_ONLY in str(enable_cache), enable_cache
