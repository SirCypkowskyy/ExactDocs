"""#756: the Cloud Run runners. The dispatcher starts a one-shot runner only for this
repository's own runs, refuses (and cancels) the rest, and the runner image stays pinned.

See docs/releasing/runners.md "Cloud Run runners".
"""

import hashlib
import hmac
import importlib.util
import io
import json
import os
import re
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

from fake_commands import WriteFakeCommands

ROOT = Path(__file__).resolve().parents[4]
SOURCES = ROOT / "deploy" / "runners" / "cloudrun"


def _load(name: str, path: Path) -> ModuleType:
    """A standalone script, loaded by its path (it is not in a package)."""
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dispatcher = _load("cloud_run_dispatcher", SOURCES / "dispatcher" / "dispatcher.py")
cloud_run = _load("cloud_run_deploy", ROOT / "deploy" / "runners" / "cloud_run.py")

SECRET = "test-webhook-secret"
REPO = "Owner/Repo"
ENV = {
    "GITHUB_REPOSITORY": REPO,
    "GITHUB_TOKEN": "test-token",
    "WEBHOOK_SECRET": SECRET,
    "RUNNER_JOB": "projects/p/locations/europe-west1/jobs/exactdocs-ci-runner",
    "ALLOWED_ACTORS": "dependabot[bot]",
}
CLOUD_RUN = ["self-hosted", "linux", "X64", "exactdocs", "cloudrun"]
GCP = ["self-hosted", "linux", "ARM64", "exactdocs", "gcp"]


def payload(
    *,
    action: str = "queued",
    labels: list[str] = CLOUD_RUN,
    repo: str = "owner/repo",
    sender: str = "Owner",
    job_id: object = 42,
    run_id: object = 7,
) -> dict[str, Any]:
    return {
        "action": action,
        "repository": {"full_name": repo, "owner": {"login": "Owner"}},
        "sender": {"login": sender},
        "workflow_job": {"id": job_id, "run_id": run_id, "labels": labels},
    }


def run(head: str = "Owner/Repo", actor: str = "Owner") -> dict[str, Any]:
    return {"head_repository": {"full_name": head}, "triggering_actor": {"login": actor}}


def sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class FakeHandler(dispatcher.Handler):
    """Drives the handler without a socket."""

    def __init__(self, body: bytes, headers: dict[str, str]) -> None:
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.headers = headers
        self.status = None

    def send_response(self, code: int, message: str | None = None) -> None:  # ruff: ignore[unused-method-parameter]
        self.status = code

    def send_header(self, keyword: str, value: str) -> None:
        pass

    def end_headers(self) -> None:
        pass


class FakeApis:
    """Records the HTTP calls and answers them like GitHub and Google would."""

    def __init__(self, the_run: dict[str, Any] | None = None, **errors: int) -> None:
        self.calls: list[tuple[str, str, object]] = []
        self.run = run() if the_run is None else the_run
        self.errors = errors

    def __call__(self, method: str, url: str, headers: object, payload: object = None) -> object:  # ruff: ignore[unused-method-parameter]
        self.calls.append((method, url, payload))
        for fragment, status in self.errors.items():
            if fragment in url.replace("-", "_"):
                raise dispatcher.HttpError(status, "{}")
        if url.endswith("/actions/runs/7"):
            return self.run
        if url.endswith("generate-jitconfig"):
            return {"encoded_jit_config": "jit", "runner": {"id": 99}}
        if "metadata.google.internal" in url:
            return {"access_token": "google-token"}
        return None

    def kinds(self) -> list[str]:
        return [f"{method} {url.rsplit('/', 1)[-1]}" for method, url, _ in self.calls]


def post(
    body_payload: object,
    monkeypatch: pytest.MonkeyPatch,
    apis: FakeApis | None = None,
    *,
    event: str = "workflow_job",
    signature: str | None = None,
) -> tuple[int | None, str, FakeApis]:
    apis = apis or FakeApis()
    monkeypatch.setattr(dispatcher, "http_json", apis)
    monkeypatch.setattr(dispatcher.Handler, "env", ENV)
    body = json.dumps(body_payload).encode()
    headers = {
        "Content-Length": str(len(body)),
        "X-GitHub-Event": event,
        "X-Hub-Signature-256": sign(body) if signature is None else signature,
    }
    handler = FakeHandler(body, headers)
    handler.do_POST()
    return handler.status, handler.wfile.getvalue().decode(), apis


# ---------------------------------------------------------------- the webhook's checks


def test_a_valid_signature_passes() -> None:
    assert dispatcher.signature_ok(SECRET, b"{}", sign(b"{}"))


@pytest.mark.parametrize(
    ("secret", "header"),
    [
        (SECRET, sign(b"{}", "other")),
        (SECRET, None),
        (SECRET, sign(b"{}").removeprefix("sha256=")),
        ("", sign(b"{}", "")),
    ],
)
def test_a_wrong_missing_or_unprefixed_signature_fails(secret: str, header: str | None) -> None:
    assert not dispatcher.signature_ok(secret, b"{}", header)


def test_settings_strip_newlines_and_need_every_value() -> None:
    values = dispatcher.settings(
        {**ENV, "GITHUB_TOKEN": "test-token\r\n", "WEBHOOK_SECRET": SECRET}
    )
    assert values == ENV
    with pytest.raises(SystemExit):
        dispatcher.settings({**ENV, "WEBHOOK_SECRET": "\n"})


def test_a_queued_job_with_the_cloud_run_labels_is_ours() -> None:
    job = dispatcher.ours("workflow_job", payload(labels=["Self-Hosted", *CLOUD_RUN[1:]]), REPO)
    assert job is not None
    assert job["id"] == 42


@pytest.mark.parametrize(
    "labels", [["self-hosted"], ["self-hosted", "Linux", "X64"], ["exactdocs"]]
)
def test_a_job_a_cloud_run_runner_could_take_is_ours(labels: list[str]) -> None:
    """A runner takes any queued job whose labels it all has, ``cloudrun`` or not: a fork's
    ``[self-hosted]`` job must be refused too, or it could take a runner started for another job."""
    assert dispatcher.ours("workflow_job", payload(labels=labels), REPO) is not None


@pytest.mark.parametrize(
    ("event", "body"),
    [
        ("push", payload()),
        ("workflow_job", payload(action="completed")),
        ("workflow_job", payload(repo="other/repo")),
        ("workflow_job", payload(labels=GCP)),  # the VMs' jobs
        ("workflow_job", payload(labels=["ubuntu-24.04"])),
        ("workflow_job", payload(labels=[*CLOUD_RUN, "gpu"])),  # a label the runner lacks
        ("workflow_job", payload(labels=[])),
        ("workflow_job", payload(job_id="42")),
        ("workflow_job", payload(run_id=None)),
    ],
)
def test_any_other_event_or_job_is_not_ours(event: str, body: dict[str, Any]) -> None:
    assert dispatcher.ours(event, body, REPO) is None


def test_the_owners_run_from_this_repository_is_served() -> None:
    assert dispatcher.refusal(payload(), run(), REPO, frozenset()) is None


def test_an_allowed_actor_is_served() -> None:
    body = payload(sender="dependabot[bot]")
    the_run = run(actor="dependabot[bot]")
    assert dispatcher.refusal(body, the_run, REPO, frozenset({"dependabot[bot]"})) is None


@pytest.mark.parametrize(
    ("body", "the_run", "reason"),
    [
        (payload(), run(head="someone/Repo"), "head repository someone/Repo"),
        (payload(), {}, "head repository unknown"),
        (payload(sender="someone"), run(), "sender someone"),
        (payload(), run(actor="someone"), "triggering actor someone"),
    ],
)
def test_a_fork_or_another_actor_is_refused(
    body: dict[str, Any], the_run: dict[str, Any], reason: str
) -> None:
    refused = dispatcher.refusal(body, the_run, REPO, frozenset({"dependabot[bot]"}))
    assert refused is not None
    assert refused.startswith(reason)


# ---------------------------------------------------------------- the handler


def test_a_bad_signature_is_rejected_before_anything_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    status, _, apis = post(payload(), monkeypatch, signature=sign(b"other"))
    assert status == 401
    assert apis.calls == []


def test_a_job_that_is_not_ours_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    status, text, apis = post(payload(labels=GCP), monkeypatch)
    assert (status, text) == (200, "ignored")
    assert apis.calls == []


def test_a_served_job_starts_one_runner_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    status, text, apis = post(payload(), monkeypatch)
    assert (status, text) == (202, "started")
    assert apis.kinds() == [
        "GET 7",
        "POST generate-jitconfig",
        "GET token",
        "POST exactdocs-ci-runner:run",
    ]
    jit = apis.calls[1][2]
    assert jit == {
        "name": "cloudrun-42",
        "runner_group_id": 1,
        "labels": list(dispatcher.RUNNER_LABELS),
    }
    assert [label.lower() for label in dispatcher.RUNNER_LABELS] == [x.lower() for x in CLOUD_RUN]
    execution = apis.calls[3][2]
    assert execution == {
        "overrides": {"containerOverrides": [{"env": [{"name": "JIT_CONFIG", "value": "jit"}]}]}
    }


def test_a_redelivered_webhook_starts_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    status, text, apis = post(payload(), monkeypatch, FakeApis(generate_jitconfig=409))
    assert (status, text) == (202, "duplicate")
    assert apis.kinds() == ["GET 7", "POST generate-jitconfig"]


def test_a_failed_start_removes_the_registered_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    status, text, apis = post(payload(), monkeypatch, FakeApis(exactdocs_ci_runner=403))
    assert (status, text) == (502, "dispatch failed")
    assert apis.kinds()[-1] == "DELETE 99"


def test_a_refused_job_gets_its_run_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    status, text, apis = post(payload(), monkeypatch, FakeApis(run(head="someone/Repo")))
    assert (status, text) == (202, "refused")
    assert apis.kinds() == ["GET 7", "POST cancel"]
    assert apis.calls[1][1].endswith("/repos/Owner/Repo/actions/runs/7/cancel")


def test_a_fork_job_without_the_cloud_run_label_gets_its_run_cancelled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    apis = FakeApis(run(head="someone/Repo", actor="someone"))
    status, text, _ = post(payload(labels=["self-hosted"], sender="someone"), monkeypatch, apis)
    assert (status, text) == (202, "refused")
    assert apis.kinds() == ["GET 7", "POST cancel"]


def test_a_run_that_already_finished_is_not_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    apis = FakeApis(run(actor="someone"), cancel=409)
    status, text, _ = post(payload(), monkeypatch, apis)
    assert (status, text) == (202, "refused")


# ---------------------------------------------------------------- the runner's entrypoint

ENTRYPOINT = SOURCES / "runner" / "entrypoint.sh"


def _entrypoint(
    tmp_path: Path, fake_commands: WriteFakeCommands, run_sh: str, **env: str
) -> subprocess.CompletedProcess[str]:
    fake_commands({"run.sh": run_sh}, directory=tmp_path)  # the runner's own, not on PATH
    return subprocess.run(
        ["/bin/sh", str(ENTRYPOINT)],
        env={
            "PATH": os.environ["PATH"],
            "RUNNER_DIR": str(tmp_path),
            "RUNNER_POLL_SECONDS": "1",
            **env,
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_the_runner_needs_its_configuration(
    tmp_path: Path, fake_commands: WriteFakeCommands
) -> None:
    result = _entrypoint(tmp_path, fake_commands, "exit 0\n")
    assert result.returncode == 2
    assert "JIT_CONFIG is not set" in result.stderr


def test_the_runner_runs_one_job_and_exits_with_its_status(
    tmp_path: Path, fake_commands: WriteFakeCommands
) -> None:
    run_sh = (
        'echo "args: $*"; echo "env: ${JIT_CONFIG:-unset}"\n'
        "mkdir -p _diag && touch _diag/Worker_1.log && sleep 2 && exit 3\n"
    )
    result = _entrypoint(
        tmp_path, fake_commands, run_sh, JIT_CONFIG="the-config", RUNNER_IDLE_TIMEOUT="1"
    )
    assert result.returncode == 3
    assert "args: --jitconfig the-config" in result.stdout
    assert "env: unset" in result.stdout  # the job's steps do not inherit it


def test_a_runner_that_gets_no_job_stops_after_the_idle_timeout(
    tmp_path: Path, fake_commands: WriteFakeCommands
) -> None:
    result = _entrypoint(
        tmp_path, fake_commands, "exec sleep 50\n", JIT_CONFIG="c", RUNNER_IDLE_TIMEOUT="2"
    )
    assert result.returncode == 0
    assert "No job reached this runner within 2s" in result.stderr


# ---------------------------------------------------------------- pins and deployment

RUNNER_DOCKERFILE = (SOURCES / "runner" / "Dockerfile").read_text(encoding="utf-8")


def test_the_actions_runner_is_pinned_by_version_and_sha256() -> None:
    assert re.search(r"^ARG RUNNER_VERSION=\d+\.\d+\.\d+$", RUNNER_DOCKERFILE, re.MULTILINE)
    assert re.search(r"^ARG RUNNER_SHA256=[0-9a-f]{64}$", RUNNER_DOCKERFILE, re.MULTILINE)
    assert "sha256sum -c -" in RUNNER_DOCKERFILE


def test_the_runner_has_the_hadolint_that_ci_pins() -> None:
    """CI's lint job runs hadolint with Docker where it has Docker and the image's binary here."""
    lint = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    step = next(s for s in lint["jobs"]["lint"]["steps"] if s.get("name") == "hadolint")
    pinned = re.findall(r"hadolint/hadolint:[\w.]+@sha256:[0-9a-f]{64}", step["run"])
    assert pinned
    assert f"FROM {pinned[0]} AS hadolint\n" in RUNNER_DOCKERFILE
    assert "COPY --from=hadolint /bin/hadolint /usr/local/bin/hadolint" in RUNNER_DOCKERFILE


def test_the_dispatcher_gets_its_settings_in_one_flag() -> None:
    env = cloud_run.dispatcher_env("Owner/Repo", "projects/p/jobs/j", ["dependabot[bot]", "bot2"])
    assert env == {
        "GITHUB_REPOSITORY": "Owner/Repo",
        "RUNNER_JOB": "projects/p/jobs/j",
        "ALLOWED_ACTORS": "dependabot[bot],bot2",
    }
    assert dispatcher.settings({**env, "GITHUB_TOKEN": "t", "WEBHOOK_SECRET": "s"})


def test_gcloud_starts_without_cmd_exe_on_windows(tmp_path: Path) -> None:
    assert cloud_run.gcloud_command("/usr/bin/gcloud") == ["/usr/bin/gcloud"]
    sdk = tmp_path / "google-cloud-sdk"
    (sdk / "bin").mkdir(parents=True)
    (sdk / "lib").mkdir()
    (sdk / "platform" / "bundledpython").mkdir(parents=True)
    (sdk / "bin" / "gcloud.cmd").write_text("@echo off\n", encoding="utf-8")
    (sdk / "lib" / "gcloud.py").write_text("", encoding="utf-8")
    (sdk / "platform" / "bundledpython" / "python.exe").write_bytes(b"")
    command = cloud_run.gcloud_command(str(sdk / "bin" / "gcloud.cmd"))
    assert command == [
        str((sdk / "platform" / "bundledpython" / "python.exe").resolve()),
        str((sdk / "lib" / "gcloud.py").resolve()),
    ]


def test_an_image_tag_changes_only_with_its_sources(tmp_path: Path) -> None:
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    first = cloud_run.image_tag(tmp_path)
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "x.pyc").write_bytes(b"x")
    assert cloud_run.image_tag(tmp_path) == first
    (tmp_path / "Dockerfile").write_text("FROM scratch\r\n", encoding="utf-8")
    assert cloud_run.image_tag(tmp_path) == first  # a Windows checkout builds the same image
    (tmp_path / "entrypoint.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    assert cloud_run.image_tag(tmp_path) != first


def test_secrets_are_kept_in_the_env_file_and_never_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[tuple[str, ...], str | None]] = []

    def gcloud(*args: str, check: bool = True, stdin: str | None = None) -> tuple[int, str]:  # ruff: ignore[unused-function-parameter]
        calls.append((args, stdin))
        return (1, "") if "describe" in args else (0, "")

    monkeypatch.setattr(cloud_run, "gcloud", gcloud)
    env_file = tmp_path / ".env.runners"
    env_file.write_text("OTHER=kept\n", encoding="utf-8")
    cloud_run.store_secrets(cloud_run.Config("p", "europe-west1"), env_file, lambda _: "the-token")
    values = cloud_run.read_env(env_file)
    assert values["OTHER"] == "kept"
    assert values["EXACTDOCS_CI_GITHUB_TOKEN"] == "the-token"
    webhook = values["EXACTDOCS_CI_WEBHOOK_SECRET"]
    assert re.fullmatch(r"[0-9a-f]{64}", webhook)
    created = {args[2]: stdin for args, stdin in calls if args[:2] == ("secrets", "create")}
    assert created == {
        "exactdocs-ci-github-token": "the-token",
        "exactdocs-ci-webhook-secret": webhook,
    }
    printed = capsys.readouterr()
    assert "the-token" not in printed.out + printed.err
    assert webhook not in printed.out + printed.err
    assert all("the-token" not in " ".join(args) for args, _ in calls)
