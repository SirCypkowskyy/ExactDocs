"""CI runs on our GCP self-hosted runners or, with ``RUNNER_MODE=ephemeral``, on one-shot Cloud Run
runners (#756); a fork's code never reaches either, a job that needs Docker never gets a Cloud Run
runner, and nothing that publishes (or holds a token that could) runs self-hosted.

See docs/decisions/ci-runners.md and docs/releasing/runners.md.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
ACTIONS = sorted((ROOT / ".github" / "actions").glob("*/action.yml"))
GCP = ["self-hosted", "linux", "ARM64", "exactdocs", "gcp"]
"""The one label set of every self-hosted job: ``gcp`` keeps jobs off any other runner."""
CLOUD_RUN = ["self-hosted", "linux", "X64", "exactdocs", "cloudrun"]
"""The one-shot Cloud Run runners (deploy/runners/cloudrun): no Docker, amd64."""


def _in_expression(labels: list[str]) -> str:
    return "fromJSON('" + str(labels).replace("'", '"').replace(" ", "") + "')"


GCP_IN_EXPRESSION = _in_expression(GCP)
CLOUD_RUN_IN_EXPRESSION = _in_expression(CLOUD_RUN)
MODES = ("vars.RUNNER_MODE == 'self-hosted'", "vars.RUNNER_MODE == 'ephemeral'")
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
HOSTED_LABELS = {"ubuntu-24.04", "ubuntu-24.04-arm", "macos-15"}
WRITE_SCOPES = {"id-token", "packages", "contents", "pages", "attestations", "deployments"}
PUBLISHING_SECRET = re.compile(
    r"secrets\.\w*(PYPI|NPM|DOCKER|GHCR|REGISTRY|COSIGN|SIGNING|PUBLISH|DEPLOY|RELEASE)",
    re.IGNORECASE,
)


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
def test_every_self_hosted_job_asks_for_the_gcp_or_the_cloud_run_runners(
    runs_on: str | list[str],
) -> None:
    if isinstance(runs_on, list):
        assert runs_on == GCP
    else:
        rest = runs_on.replace(GCP_IN_EXPRESSION, "").replace(CLOUD_RUN_IN_EXPRESSION, "")
        for mode in MODES:
            rest = rest.replace(mode, "")
        assert "self-hosted" not in rest, runs_on


def _alternatives(runs_on: str) -> list[str]:
    """The ``a && b || c && d || e`` branches of a runs-on expression."""
    return [branch.strip() for branch in runs_on.removeprefix("${{").removesuffix("}}").split("||")]


@pytest.mark.parametrize("runs_on", RUNS_ON)
def test_the_cloud_run_runners_are_picked_only_in_ephemeral_mode(runs_on: str | list[str]) -> None:
    """Turning RUNNER_MODE away from ``ephemeral`` must take every job off Cloud Run, for example
    while the dispatcher is not deployed (a job would wait for a runner that never comes)."""
    if not isinstance(runs_on, str) or CLOUD_RUN_IN_EXPRESSION not in runs_on:
        return
    for branch in _alternatives(runs_on):
        if CLOUD_RUN_IN_EXPRESSION in branch:
            assert "vars.RUNNER_MODE == 'ephemeral' &&" in branch, runs_on
            assert GCP_IN_EXPRESSION not in branch, runs_on


def _needs_docker(job: dict[str, Any]) -> bool:
    """Service containers, a job container, a Docker action or image, or a step line that runs
    the docker CLI."""
    if "services" in job or "container" in job:
        return True
    for step in job.get("steps", []):
        if str(step.get("uses", "")).startswith(("docker/", "docker://")):
            return True
        if any(
            line.strip().startswith("docker ") for line in str(step.get("run", "")).splitlines()
        ):
            return True
    return False


@pytest.mark.parametrize(
    "job",
    [
        {"services": {"postgres": {"image": "postgres"}}},
        {"container": "python:3.14"},
        {"steps": [{"uses": "docker/build-push-action@v7"}]},
        {"steps": [{"uses": "docker://alpine:3"}]},
        {"steps": [{"run": "uv sync\n  docker run --rm alpine true"}]},
    ],
)
def test_every_way_a_job_uses_docker_is_found(job: dict[str, Any]) -> None:
    assert _needs_docker(job)


def test_a_job_without_docker_is_not_flagged() -> None:
    assert not _needs_docker({"steps": [{"uses": "actions/checkout@v7"}, {"run": "uv sync"}]})


DOCKER_JOBS = {
    f"{path.name}:{name}": job
    for path in WORKFLOWS
    for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items()
    if _needs_docker(job)
}


def test_the_docker_jobs_are_found() -> None:
    assert {"integration.yml:python", "integration.yml:image", "release.yml:image-scan"} <= set(
        DOCKER_JOBS
    )


@pytest.mark.parametrize("job", sorted(DOCKER_JOBS))
def test_a_job_that_needs_docker_never_gets_a_cloud_run_runner(job: str) -> None:
    """Cloud Run cannot run Docker: such a job would fail there."""
    assert "cloudrun" not in str(DOCKER_JOBS[job].get("runs-on")), job


@pytest.mark.parametrize(("runs_on", "on"), JOBS)
def test_a_pull_request_from_a_fork_gets_a_hosted_runner(
    runs_on: str | list[str], on: dict[str, Any], request: pytest.FixtureRequest
) -> None:
    assert "pull_request_target" not in on
    if request.node.callspec.id in HOSTED_GATES | PUBLISHING:
        _hosted_only(runs_on)
        return
    if "pull_request" not in on or (isinstance(runs_on, str) and runs_on in HOSTED_LABELS):
        return  # a plain hosted label cannot send a fork to our runners
    assert isinstance(runs_on, str), runs_on
    assert NOT_A_FORK in runs_on, runs_on
    assert runs_on.endswith(f"|| {HOSTED} }}}}"), runs_on
    for branch in _alternatives(runs_on):
        if "self-hosted" in branch:
            assert NOT_A_FORK in branch, runs_on


def _hosted_only(runs_on: str | list[str]) -> None:
    """A plain hosted label, or an expression that can only pick hosted ones."""
    if isinstance(runs_on, str) and runs_on.startswith("${{"):
        assert "self-hosted" not in runs_on, runs_on
        assert "RUNNER_MODE" not in runs_on, runs_on
        assert set(re.findall(r"'([^']+)'", runs_on)) <= HOSTED_LABELS | {"arm64"}, runs_on
    else:
        assert runs_on in HOSTED_LABELS, runs_on


@pytest.mark.parametrize("runs_on", [job for job in RUNS_ON if job.id in PUBLISHING])
def test_a_publishing_job_runs_only_on_hosted_runners(runs_on: str | list[str]) -> None:
    _hosted_only(runs_on)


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
    off on self-hosted runners too. A Cloud Run runner starts empty and downloads from PyPI."""
    assert enable_cache in {None, False} or ON_HOSTED_ONLY in str(enable_cache), enable_cache


RELEASE_GATES = {"release.yml:eval", "release.yml:image-scan", "eval.yml:eval"}
"""Jobs a release waits for: they may pick the GCP runners only in ``self-hosted`` mode, so a
release never waits for VMs that are not running (#786)."""


@pytest.mark.parametrize("runs_on", [job for job in RUNS_ON if job.id in RELEASE_GATES])
def test_a_release_gate_picks_the_gcp_runners_only_in_self_hosted_mode(
    runs_on: str | list[str],
) -> None:
    assert isinstance(runs_on, str), runs_on
    for branch in _alternatives(runs_on):
        if GCP_IN_EXPRESSION in branch:
            assert branch.startswith("vars.RUNNER_MODE == 'self-hosted' &&"), runs_on


@pytest.mark.parametrize(
    "listed",
    [HOSTED_GATES, PUBLISHING, RELEASE_GATES],
    ids=["hosted gates", "publishing", "release gates"],
)
def test_every_listed_job_exists(listed: set[str]) -> None:
    assert {job.id for job in JOBS} >= listed


@pytest.mark.parametrize("path", WORKFLOWS + ACTIONS, ids=lambda path: str(path.relative_to(ROOT)))
def test_external_actions_and_reusable_workflows_are_sha_pinned(path: Path) -> None:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    jobs = [document["runs"]] if path in ACTIONS else document["jobs"].values()
    for job in jobs:
        for entry in [job, *job.get("steps", [])]:
            action = entry.get("uses", "")
            if action.startswith("docker://"):
                assert re.fullmatch(r"docker://[^@]+@sha256:[0-9a-f]{64}", action), action
            elif action and not action.startswith("./"):
                assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", action), action
