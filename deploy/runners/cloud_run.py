"""Deploy, inspect or remove the one-shot Cloud Run runners on Google Cloud (#756).

Usage:
    python deploy/runners/cloud_run.py secrets  --project PROJECT
    python deploy/runners/cloud_run.py deploy   --project PROJECT [--region europe-west1]
    python deploy/runners/cloud_run.py status   --project PROJECT [--region europe-west1]
    python deploy/runners/cloud_run.py teardown --project PROJECT [--region europe-west1]

`secrets` keeps the two values in the gitignored `.env.runners` file and copies them into Secret
Manager: it generates the webhook secret and asks for the GitHub token on the terminal. The script
never prints a secret value. See docs/releasing/runners.md "Cloud Run runners".
"""

import argparse
import getpass
import hashlib
import json
import os
import re
import secrets as random_secrets
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "deploy" / "runners" / "cloudrun"
PREFIX = "exactdocs-ci"
REPOSITORY = PREFIX  # the Artifact Registry repository
DISPATCHER = f"{PREFIX}-dispatcher"
RUNNER = f"{PREFIX}-runner"
BUILDER = f"{PREFIX}-builder"
# Names of the Secret Manager entries, never their values (those go to gcloud on stdin).
TOKEN_ENTRY = f"{PREFIX}-github-token"
WEBHOOK_ENTRY = f"{PREFIX}-webhook-secret"
APIS = [
    "run.googleapis.com",
    "cloudbuild.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "iam.googleapis.com",
]
RUNNER_SIZE = ["--cpu=4", "--memory=16Gi", "--task-timeout=2h", "--max-retries=0", "--tasks=1"]
"""One task per execution. The longest Docker-free CI job has a 45-minute timeout. The container's
filesystem is in memory, so the memory also holds the checkout, the venv and the caches."""
IDLE_TIMEOUT = 600
"""Seconds a runner waits for its job before it exits (runner/entrypoint.sh)."""
DEFAULT_ACTORS = ("dependabot[bot]",)
"""Served besides the repository owner. Dependabot's pull requests come from this repository's
branches, run with a read-only token and no secrets, and get their CI on these runners too."""

ENV_FILE = ROOT / ".env.runners"
ENV_KEYS = {
    TOKEN_ENTRY: "EXACTDOCS_CI_GITHUB_TOKEN",
    WEBHOOK_ENTRY: "EXACTDOCS_CI_WEBHOOK_SECRET",
}


def gcloud_command(exe: str) -> list[str]:
    """How to start gcloud: on Windows its Python, not ``gcloud.cmd``.

    A ``.cmd`` file runs in cmd.exe, which reads ``^``, ``(``, ``)``, ``&`` and ``|`` in the
    arguments (``--format=value(name)``). ``gcloud.cmd`` only starts ``lib/gcloud.py`` with the
    SDK's Python (``CLOUDSDK_PYTHON``, else the bundled one), so the script does that itself.

    Returns:
        The command line that starts gcloud, before its arguments.

    Raises:
        SystemExit: gcloud's Python or ``lib/gcloud.py`` cannot be found.
    """
    if not exe.lower().endswith((".cmd", ".bat")):
        return [exe]
    sdk = Path(exe).resolve().parent.parent
    bundled = sdk / "platform" / "bundledpython" / "python.exe"
    python = os.environ.get("CLOUDSDK_PYTHON") or (str(bundled) if bundled.is_file() else "")
    entry = sdk / "lib" / "gcloud.py"
    if not python or not entry.is_file():
        raise SystemExit(f"cannot find gcloud's Python next to {exe}; set CLOUDSDK_PYTHON")
    return [python, str(entry)]


def gcloud(*args: str, check: bool = True, stdin: str | None = None) -> tuple[int, str]:
    """Run gcloud; stderr goes to the console, stdin is not echoed.

    Returns:
        The exit code and the stripped stdout.

    Raises:
        SystemExit: gcloud is not on PATH, or it failed and ``check`` is set.
    """
    exe = shutil.which("gcloud")
    if exe is None:
        raise SystemExit("gcloud is not on PATH")
    print("+ gcloud " + " ".join(args), flush=True)
    result = subprocess.run(
        [*gcloud_command(exe), *args], input=stdin, stdout=subprocess.PIPE, text=True, check=False
    )
    if check and result.returncode != 0:
        raise SystemExit(f"gcloud {' '.join(args[:2])} failed ({result.returncode})")
    return result.returncode, result.stdout.strip()


def exists(*args: str) -> bool:
    """Whether a `gcloud ... describe` finds the resource.

    Returns:
        True when the describe command succeeds.
    """
    code, _ = gcloud(*args, "--format=value(name)", check=False)
    return code == 0


def github_repository() -> str:
    """The GitHub repository of the `origin` remote.

    Returns:
        Its owner/name.

    Raises:
        SystemExit: the remote's URL is not a GitHub repository.
    """
    git = shutil.which("git") or "git"
    url = subprocess.run(
        [git, "-C", str(ROOT), "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if match is None:
        raise SystemExit(f"cannot read owner/name from origin {url}")
    return match.group(1)


def image_tag(source: Path) -> str:
    """Tag an image with the hash of its build context, so unrelated commits reuse the image.

    Returns:
        The first 16 hex digits of the SHA-256 of the context's paths and contents.
    """
    digest = hashlib.sha256()
    files = [p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    for path in sorted(files):
        digest.update(path.relative_to(source).as_posix().encode() + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()[:16]


class Config:
    """Names derived from the project and the region."""

    def __init__(self, project: str, region: str) -> None:
        self.project = project
        self.region = region
        self.p = f"--project={project}"
        self.r = f"--region={region}"
        registry = f"{region}-docker.pkg.dev/{project}/{REPOSITORY}"
        self.runner_image = f"{registry}/runner:{image_tag(SOURCES / 'runner')}"
        self.dispatcher_image = f"{registry}/dispatcher:{image_tag(SOURCES / 'dispatcher')}"
        self.job_name = f"projects/{project}/locations/{region}/jobs/{RUNNER}"
        self.bucket = f"gs://{project}-{PREFIX}-builds"

    def account(self, name: str) -> str:
        """The email of one of the service accounts.

        Returns:
            ``name@project.iam.gserviceaccount.com``.
        """
        return f"{name}@{self.project}.iam.gserviceaccount.com"


def read_env(path: Path) -> dict[str, str]:
    """The KEY=value lines of an env file.

    Returns:
        The values by key; none if the file does not exist.
    """
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.lstrip().startswith("#"):
                values[key.strip()] = value.strip()
    return values


def write_env(path: Path, key: str, value: str) -> None:
    """Set one key in an env file, keeping the other lines."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [line for line in lines if line.partition("=")[0].strip() != key]
    path.write_text("\n".join([*lines, f"{key}={value}"]) + "\n", encoding="utf-8")


def store_secrets(
    cfg: Config,
    env_file: Path = ENV_FILE,
    ask: Callable[[str], str] = getpass.getpass,
    *,
    prompt: bool = True,
) -> None:
    """Fill the env file and create the Secret Manager secrets that are missing.

    The webhook secret is generated; the GitHub token is asked for on the terminal.
    """
    env = read_env(env_file)
    if not env.get(ENV_KEYS[WEBHOOK_ENTRY]):
        write_env(env_file, ENV_KEYS[WEBHOOK_ENTRY], random_secrets.token_hex(32))
        print(f"Generated {ENV_KEYS[WEBHOOK_ENTRY]} in {env_file.name}.", flush=True)
    if not env.get(ENV_KEYS[TOKEN_ENTRY]):
        if not prompt:
            print(f"{ENV_KEYS[TOKEN_ENTRY]} is not in {env_file.name}; run without --no-prompt.")
        else:
            token = ask("GitHub token (input hidden): ").strip()
            if token:
                write_env(env_file, ENV_KEYS[TOKEN_ENTRY], token)
    env = read_env(env_file)
    gcloud("services", "enable", "secretmanager.googleapis.com", cfg.p)
    for entry, key in ENV_KEYS.items():
        if not env.get(key):
            continue
        if exists("secrets", "describe", entry, cfg.p):
            print(f"Secret {entry} already exists; left unchanged. Add a version to rotate it.")
            continue
        gcloud(
            "secrets",
            "create",
            entry,
            "--replication-policy=automatic",
            "--data-file=-",
            cfg.p,
            "--format=none",
            stdin=env[key],
        )


def build(cfg: Config, image: str, source: Path, machine: str | None) -> None:
    """Build and push one image with Cloud Build, running as the builder account."""
    options = {"logging": "GCS_ONLY"}  # logs in the staging bucket, so `submit` can stream them
    if machine:
        options["machineType"] = machine
    config = {
        "steps": [{"name": "gcr.io/cloud-builders/docker", "args": ["build", "-t", image, "."]}],
        "images": [image],
        "serviceAccount": f"projects/{cfg.project}/serviceAccounts/{cfg.account(BUILDER)}",
        "options": options,
        "logsBucket": f"{cfg.bucket}/logs",
        "timeout": "3600s",
    }
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "cloudbuild.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        gcloud(
            "builds",
            "submit",
            str(source),
            f"--config={path}",
            f"--region={cfg.region}",
            f"--gcs-source-staging-dir={cfg.bucket}/source",
            cfg.p,
        )


def _accounts_and_storage(cfg: Config) -> None:
    """Create the image repository, the service accounts and the build bucket; grant roles."""
    if not exists(
        "artifacts", "repositories", "describe", REPOSITORY, f"--location={cfg.region}", cfg.p
    ):
        gcloud(
            "artifacts",
            "repositories",
            "create",
            REPOSITORY,
            "--repository-format=docker",
            f"--location={cfg.region}",
            "--description=ExactDocs CI runner images",
            cfg.p,
        )
    for name, title in (
        (DISPATCHER, "ExactDocs CI dispatcher"),
        (RUNNER, "ExactDocs CI runner (no roles)"),
        (BUILDER, "ExactDocs CI image builder"),
    ):
        if not exists("iam", "service-accounts", "describe", cfg.account(name), cfg.p):
            gcloud("iam", "service-accounts", "create", name, f"--display-name={title}", cfg.p)
    if not exists("storage", "buckets", "describe", cfg.bucket, cfg.p):
        gcloud(
            "storage",
            "buckets",
            "create",
            cfg.bucket,
            f"--location={cfg.region}",
            "--uniform-bucket-level-access",
            cfg.p,
        )
    # Cloud Build runs as its own account, so the project's default compute account needs no role.
    builder = f"--member=serviceAccount:{cfg.account(BUILDER)}"
    gcloud(
        "projects",
        "add-iam-policy-binding",
        cfg.project,
        builder,
        "--role=roles/logging.logWriter",
        "--condition=None",
        "--format=none",
    )
    # Cloud Build reads the logs bucket itself (storage.buckets.get), which object roles do not
    # grant. The binding is on this bucket only.
    gcloud(
        "storage",
        "buckets",
        "add-iam-policy-binding",
        cfg.bucket,
        builder,
        "--role=roles/storage.admin",
        cfg.p,
        "--format=none",
    )
    gcloud(
        "artifacts",
        "repositories",
        "add-iam-policy-binding",
        REPOSITORY,
        f"--location={cfg.region}",
        builder,
        "--role=roles/artifactregistry.writer",
        cfg.p,
        "--format=none",
    )


def deploy(cfg: Config, actors: Sequence[str] = DEFAULT_ACTORS) -> None:
    """Create everything that is missing, build changed images, deploy the job and the service.

    Raises:
        SystemExit: a gcloud command failed, or the secrets do not exist yet.
    """
    gcloud("projects", "describe", cfg.project, "--format=value(projectId)")
    gcloud("services", "enable", *APIS, cfg.p)
    _accounts_and_storage(cfg)
    # Images are tagged with the hash of their sources, so a rerun reuses unchanged images.
    for image, source, machine in (
        (cfg.runner_image, "runner", "E2_HIGHCPU_8"),
        (cfg.dispatcher_image, "dispatcher", None),
    ):
        if not exists("artifacts", "docker", "images", "describe", image, cfg.p):
            build(cfg, image, SOURCES / source, machine)
    gcloud(
        "run",
        "jobs",
        "deploy",
        RUNNER,
        f"--image={cfg.runner_image}",
        f"--service-account={cfg.account(RUNNER)}",
        f"--set-env-vars=RUNNER_IDLE_TIMEOUT={IDLE_TIMEOUT}",
        *RUNNER_SIZE,
        cfg.r,
        cfg.p,
    )
    gcloud(
        "run",
        "jobs",
        "add-iam-policy-binding",
        RUNNER,
        f"--member=serviceAccount:{cfg.account(DISPATCHER)}",
        "--role=roles/run.jobsExecutorWithOverrides",
        cfg.r,
        cfg.p,
        "--format=none",
    )
    missing = [
        s for s in (TOKEN_ENTRY, WEBHOOK_ENTRY) if not exists("secrets", "describe", s, cfg.p)
    ]
    if missing:
        raise SystemExit(
            "The runner job is ready. Create these secrets (docs/releasing/runners.md), "
            f"then run deploy again: {', '.join(missing)}"
        )
    for entry in (TOKEN_ENTRY, WEBHOOK_ENTRY):
        gcloud(
            "secrets",
            "add-iam-policy-binding",
            entry,
            f"--member=serviceAccount:{cfg.account(DISPATCHER)}",
            "--role=roles/secretmanager.secretAccessor",
            "--condition=None",
            cfg.p,
            "--format=none",
        )
    env_file = Path(tempfile.mkdtemp()) / "dispatcher-env.yaml"
    # JSON is YAML; the file holds no secret (those come from Secret Manager).
    env_file.write_text(
        json.dumps(dispatcher_env(github_repository(), cfg.job_name, actors)), encoding="utf-8"
    )
    gcloud(
        "run",
        "deploy",
        DISPATCHER,
        f"--image={cfg.dispatcher_image}",
        f"--service-account={cfg.account(DISPATCHER)}",
        # GitHub cannot send Google identity tokens, and an allUsers binding is often blocked by
        # domain-restricted sharing. The webhook signature authenticates every request instead.
        "--no-invoker-iam-check",
        "--min-instances=0",
        "--max-instances=2",
        "--cpu=1",
        "--memory=256Mi",
        "--concurrency=10",
        f"--env-vars-file={env_file}",
        f"--set-secrets=GITHUB_TOKEN={TOKEN_ENTRY}:latest,WEBHOOK_SECRET={WEBHOOK_ENTRY}:latest",
        cfg.r,
        cfg.p,
    )
    _, url = gcloud(
        "run", "services", "describe", DISPATCHER, "--format=value(status.url)", cfg.r, cfg.p
    )
    print(
        f"\nWebhook payload URL: {url}\nEvents: Workflow jobs only. Content type: application/json."
    )


def dispatcher_env(repository: str, job_name: str, actors: Sequence[str]) -> dict[str, str]:
    """The dispatcher's settings, for ``--env-vars-file`` (no delimiter, no shell reads them).

    Returns:
        The environment variables by name.
    """
    return {
        "GITHUB_REPOSITORY": repository,
        "RUNNER_JOB": job_name,
        "ALLOWED_ACTORS": ",".join(actors),
    }


def status(cfg: Config) -> None:
    """The dispatcher's URL and the last runner executions."""
    gcloud(
        "run",
        "services",
        "describe",
        DISPATCHER,
        "--format=value(status.url)",
        cfg.r,
        cfg.p,
        check=False,
    )
    gcloud(
        "run",
        "jobs",
        "executions",
        "list",
        f"--job={RUNNER}",
        "--limit=10",
        "--format=table(name.basename(),status.startTime,status.completionTime,"
        "status.succeededCount,status.failedCount)",
        cfg.r,
        cfg.p,
        check=False,
    )


def teardown(cfg: Config) -> None:
    """Delete what `deploy` created; the secrets, the webhook and the token stay."""
    gcloud("run", "services", "delete", DISPATCHER, "--quiet", cfg.r, cfg.p, check=False)
    gcloud("run", "jobs", "delete", RUNNER, "--quiet", cfg.r, cfg.p, check=False)
    gcloud(
        "artifacts",
        "repositories",
        "delete",
        REPOSITORY,
        f"--location={cfg.region}",
        "--quiet",
        cfg.p,
        check=False,
    )
    for entry in (TOKEN_ENTRY, WEBHOOK_ENTRY):
        gcloud(
            "secrets",
            "remove-iam-policy-binding",
            entry,
            f"--member=serviceAccount:{cfg.account(DISPATCHER)}",
            "--role=roles/secretmanager.secretAccessor",
            "--condition=None",
            cfg.p,
            "--format=none",
            check=False,
        )
    gcloud("storage", "rm", "--recursive", cfg.bucket, cfg.p, check=False)
    gcloud(
        "projects",
        "remove-iam-policy-binding",
        cfg.project,
        f"--member=serviceAccount:{cfg.account(BUILDER)}",
        "--role=roles/logging.logWriter",
        "--condition=None",
        "--format=none",
        check=False,
    )
    for name in (DISPATCHER, RUNNER, BUILDER):
        gcloud(
            "iam", "service-accounts", "delete", cfg.account(name), "--quiet", cfg.p, check=False
        )
    print(
        f"\nLeft in place: the secrets {TOKEN_ENTRY} and {WEBHOOK_ENTRY}, the repository "
        "webhook and the enabled APIs. Delete them as docs/releasing/runners.md describes."
    )


def main(argv: Sequence[str] | None = None) -> None:
    """Parse the command line and run one command."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", choices=["secrets", "deploy", "status", "teardown"])
    parser.add_argument("--project", required=True)
    parser.add_argument("--region", default="europe-west1")
    parser.add_argument(
        "--allow-actor",
        action="append",
        dest="actors",
        help="deploy: a login served besides the repository owner (repeatable; "
        f"default: {', '.join(DEFAULT_ACTORS)})",
    )
    parser.add_argument(
        "--no-prompt", action="store_true", help="secrets: do not ask for the GitHub token"
    )
    args = parser.parse_args(argv)
    cfg = Config(args.project, args.region)
    if args.command == "secrets":
        store_secrets(cfg, prompt=not args.no_prompt)
    elif args.command == "deploy":
        deploy(cfg, args.actors or DEFAULT_ACTORS)
    else:
        {"status": status, "teardown": teardown}[args.command](cfg)


if __name__ == "__main__":
    sys.exit(main())
