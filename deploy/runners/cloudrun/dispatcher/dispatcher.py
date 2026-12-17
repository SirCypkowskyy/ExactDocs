"""Turn queued ``workflow_job`` webhooks into one-shot GitHub Actions runners on Cloud Run jobs.

The service verifies the webhook signature, checks that the job's run comes from this repository
(not a fork) and from an actor it serves, asks GitHub for a just-in-time runner configuration and
starts one execution of the runner job with it. A job a Cloud Run runner could take that is
refused gets its run cancelled, so it cannot take a runner started for another job.
Standard library only, so the image has no third-party dependencies.

Environment:
    GITHUB_REPOSITORY  owner/name of the only repository the service serves
    GITHUB_TOKEN       token that may create runners and read and cancel runs (Secret Manager)
    WEBHOOK_SECRET     secret of the repository webhook (Secret Manager)
    RUNNER_JOB         projects/PROJECT/locations/REGION/jobs/JOB
    ALLOWED_ACTORS     optional, comma-separated logins served besides the repository owner
    PORT               port to listen on (set by Cloud Run)

See docs/releasing/runners.md "Cloud Run runners".
"""

import hashlib
import hmac
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Mapping
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

RUNNER_LABELS = ("self-hosted", "Linux", "X64", "exactdocs", "cloudrun")
"""The labels the runner registers with. A job is ours when all of its labels are here."""
RUNNER_GROUP_ID = 1  # the default runner group of a repository
GITHUB_API = "https://api.github.com"
RUN_API = "https://run.googleapis.com/v2"
METADATA_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
)
MAX_BODY = 1 << 20
TIMEOUT = 8


class HttpError(Exception):
    """A non-2xx answer from GitHub or Google."""

    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status = status


def http_json(method: str, url: str, headers: Mapping[str, str], payload: object = None) -> Any:  # ruff: ignore[any-type] - decoded JSON
    """Send a request to GitHub or Google.

    Returns:
        The decoded JSON body, ``None`` for an empty body.

    Raises:
        HttpError: the answer is not 2xx.
    """
    data = None if payload is None else json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, method=method, headers=dict(headers))  # ruff: ignore[suspicious-url-open-usage] - fixed URLs
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # ruff: ignore[suspicious-url-open-usage]
            raw = response.read()
    except urllib.error.HTTPError as error:
        raise HttpError(error.code, error.read().decode(errors="replace")) from None
    return json.loads(raw) if raw else None


def signature_ok(secret: str, body: bytes, header: str | None) -> bool:
    """Whether ``X-Hub-Signature-256`` is the HMAC of the body with the webhook secret.

    Returns:
        True for a ``sha256=`` HMAC that matches, compared in constant time.
    """
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def ours(event: str | None, payload: Mapping[str, Any], repository: str) -> dict[str, Any] | None:
    """The queued job of this repository that a Cloud Run runner could take, or ``None``.

    GitHub gives a job to any runner that has all of its labels, so a job that asks only for
    ``self-hosted`` is ours too, ``cloudrun`` or not: it must pass the checks, or a fork could
    take a runner started for another job. A job with a label the runner lacks (another
    runner's, or a typo) is not ours: a runner started for it would never get it.

    Returns:
        The payload's ``workflow_job``, or ``None``.
    """
    if event != "workflow_job" or payload.get("action") != "queued":
        return None
    repo = payload.get("repository") or {}
    if str(repo.get("full_name", "")).lower() != repository.lower():
        return None
    job = payload.get("workflow_job") or {}
    labels = {str(label).lower() for label in job.get("labels") or []}
    known = {label.lower() for label in RUNNER_LABELS}
    if not labels or not labels <= known:
        return None
    if not isinstance(job.get("id"), int) or not isinstance(job.get("run_id"), int):
        return None
    return job


def _login(user: object) -> str:
    """The lower-case login of a GitHub user object, or ``""``.

    Returns:
        The login.
    """
    return str((user or {}).get("login") or "").lower() if isinstance(user, dict) else ""


def refusal(
    payload: Mapping[str, Any], run: Mapping[str, Any], repository: str, actors: frozenset[str]
) -> str | None:
    """Why the run gets no runner, or ``None`` when it is served.

    The run's code must come from a branch of this repository (``head_repository``): a fork's
    pull request never reaches a Cloud Run runner. The webhook's sender and the run's triggering
    actor must both be the repository owner or one of ``actors``.

    Returns:
        The reason, or ``None``.
    """
    head = str((run.get("head_repository") or {}).get("full_name") or "")
    if head.lower() != repository.lower():
        return f"head repository {head or 'unknown'} is not {repository}"
    owner = _login((payload.get("repository") or {}).get("owner"))
    allowed = {owner, *actors} - {""}
    for role, login in (
        ("sender", _login(payload.get("sender"))),
        ("triggering actor", _login(run.get("triggering_actor") or run.get("actor"))),
    ):
        if login not in allowed:
            return f"{role} {login or 'unknown'} is not served"
    return None


def github_headers(token: str) -> dict[str, str]:
    """The headers of every GitHub REST call.

    Returns:
        The headers, with the token as a bearer token.
    """
    return {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "exactdocs-cloud-run-dispatcher",
    }


def start(job: Mapping[str, Any], env: Mapping[str, str]) -> str:
    """Create a just-in-time runner for the job and start one runner execution.

    Returns:
        ``started``, or ``duplicate`` for a redelivered webhook.

    Raises:
        HttpError: GitHub or Google refused a call (after removing a registered runner).
        OSError: a call failed on the network.
        KeyError: an answer lacked a field.
        ValueError: an answer was not JSON.
    """
    repository = env["GITHUB_REPOSITORY"]
    headers = github_headers(env["GITHUB_TOKEN"])
    try:
        jit = http_json(
            "POST",
            f"{GITHUB_API}/repos/{repository}/actions/runners/generate-jitconfig",
            headers,
            {
                "name": f"cloudrun-{job['id']}",
                "runner_group_id": RUNNER_GROUP_ID,
                "labels": list(RUNNER_LABELS),
            },
        )
    except HttpError as error:
        if error.status == HTTPStatus.CONFLICT:  # a runner for this job exists: a redelivery
            return "duplicate"
        raise
    try:
        overrides = {
            "containerOverrides": [
                {"env": [{"name": "JIT_CONFIG", "value": jit["encoded_jit_config"]}]}
            ]
        }
        token = http_json("GET", METADATA_URL, {"Metadata-Flavor": "Google"})["access_token"]
        http_json(
            "POST",
            f"{RUN_API}/{env['RUNNER_JOB']}:run",
            {"Authorization": f"Bearer {token}"},
            {"overrides": overrides},
        )
    except HttpError, OSError, KeyError, ValueError:
        # Without an execution the registered runner would stay offline; remove it.
        http_json(
            "DELETE",
            f"{GITHUB_API}/repos/{repository}/actions/runners/{jit['runner']['id']}",
            headers,
        )
        raise
    return "started"


def handle(payload: Mapping[str, Any], job: Mapping[str, Any], env: Mapping[str, str]) -> str:
    """Serve one of our queued jobs: start a runner, or refuse it and cancel its run.

    Returns:
        ``started``, ``duplicate`` or ``refused``.

    Raises:
        HttpError: GitHub refused a call (a 409 on the cancel is not an error).
    """
    repository = env["GITHUB_REPOSITORY"]
    headers = github_headers(env["GITHUB_TOKEN"])
    run = http_json("GET", f"{GITHUB_API}/repos/{repository}/actions/runs/{job['run_id']}", headers)
    actors = frozenset(
        login.strip().lower() for login in env.get("ALLOWED_ACTORS", "").split(",") if login
    )
    reason = refusal(payload, run or {}, repository, actors - {""})
    if reason is None:
        return start(job, env)
    print(f"job {job['id']} refused: {reason}; cancelling run {job['run_id']}", flush=True)
    try:
        http_json(
            "POST", f"{GITHUB_API}/repos/{repository}/actions/runs/{job['run_id']}/cancel", headers
        )
    except HttpError as error:
        if error.status != HTTPStatus.CONFLICT:  # 409: the run already finished
            raise
    return "refused"


def settings(environ: Mapping[str, str]) -> dict[str, str]:
    """Read the configuration; secrets piped into Secret Manager often end with a newline.

    Returns:
        The stripped settings by name.

    Raises:
        SystemExit: a required variable is missing or empty.
    """
    names = ("GITHUB_REPOSITORY", "GITHUB_TOKEN", "WEBHOOK_SECRET", "RUNNER_JOB")
    values = {name: (environ.get(name) or "").strip() for name in names}
    missing = [name for name, value in values.items() if not value]
    if missing:
        message = f"missing environment variables: {', '.join(missing)}"
        raise SystemExit(message)
    values["ALLOWED_ACTORS"] = (environ.get("ALLOWED_ACTORS") or "").strip()
    return values


class Handler(BaseHTTPRequestHandler):
    """The webhook endpoint: POST only, every request signed."""

    env: ClassVar[dict[str, str]] = {}

    def do_POST(self) -> None:  # ruff: ignore[too-many-return-statements]
        """Check, filter and serve one webhook delivery."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self.reply(HTTPStatus.BAD_REQUEST, "bad length")
        if length <= 0 or length > MAX_BODY:
            too_big = length > MAX_BODY
            return self.reply(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE if too_big else HTTPStatus.BAD_REQUEST,
                "bad length",
            )
        body = self.rfile.read(length)
        signature = self.headers.get("X-Hub-Signature-256")
        if not signature_ok(self.env.get("WEBHOOK_SECRET", ""), body, signature):
            return self.reply(HTTPStatus.UNAUTHORIZED, "bad signature")
        try:
            payload = json.loads(body)
        except ValueError:
            return self.reply(HTTPStatus.BAD_REQUEST, "bad json")
        if not isinstance(payload, dict):
            return self.reply(HTTPStatus.BAD_REQUEST, "bad json")
        event = self.headers.get("X-GitHub-Event")
        job = ours(event, payload, self.env["GITHUB_REPOSITORY"])
        if job is None:
            return self.reply(HTTPStatus.OK, "ignored")
        try:
            result = handle(payload, job, self.env)
        except (HttpError, OSError, KeyError, ValueError, TypeError) as error:
            print(f"dispatch failed for job {job['id']}: {error}", file=sys.stderr, flush=True)
            return self.reply(HTTPStatus.BAD_GATEWAY, "dispatch failed")
        print(f"job {job['id']}: {result}", flush=True)
        return self.reply(HTTPStatus.ACCEPTED, result)

    def do_GET(self) -> None:
        """Nothing to see: the service only takes webhooks."""
        self.reply(HTTPStatus.NOT_FOUND, "not found")

    def reply(self, status: HTTPStatus, text: str) -> None:
        """Answer with a short plain-text body."""
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # ruff: ignore[builtin-parameter-shadowing] - the base's
        """Keep request logs short and free of headers."""
        print(f"{self.address_string()} {format % args}", flush=True)


def main() -> None:
    """Serve webhooks on ``$PORT`` until the container stops."""
    Handler.env = settings(os.environ)
    server = ThreadingHTTPServer(("", int(os.environ.get("PORT", "8080"))), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
