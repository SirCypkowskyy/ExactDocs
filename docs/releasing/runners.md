# CI/CD and runners

!!! abstract "TL;DR"
    - CI runs on our four GCP self-hosted runners (ARM64, 2 vCPU and 8 GiB each), labelled
      `[self-hosted, linux, ARM64, exactdocs, gcp]`. The decision is in
      [CI runs on our GCP self-hosted runners](../decisions/ci-runners.md).
    - The repository variable `RUNNER_MODE` is `self-hosted`, so every job of a trusted run goes
      to them, except publishing jobs and the macOS workflow. `hybrid` (any other value, or unset) moves CI, the
      docs and the release's amd64 scans back to GitHub-hosted `ubuntu-24.04`.
    - Every job that publishes, builds what is published, or holds a token that could (OIDC,
      `packages: write`, `contents: write`, `pages: write`) runs on a fresh GitHub-hosted VM in
      both modes: the release's build and publish jobs, the docs deploy, GHCR retention and the
      Azure contract suites.
    - A pull request from a fork always runs on GitHub-hosted runners, whatever
      `RUNNER_MODE` says, and only after the maintainer approves the run.
    - `ephemeral` sends CI's jobs and a pull request's docs build to one-shot Cloud Run runners
      (`[self-hosted, linux, X64, exactdocs, cloudrun]`): a container per job, started by a
      webhook and gone after the job, with nothing running in between
      ([Cloud Run runners](#cloud-run-runners)). Jobs that need Docker never go there.

## The runners

| Runner | Architecture | Cost |
|---|---|---|
| GitHub-hosted `ubuntu-24.04` | amd64 | free for a public repository (standard runners do not use the plan's included minutes) |
| GitHub-hosted `macos-15` | ARM64 | free for a public repository |
| GitHub-hosted `ubuntu-24.04-arm` | ARM64 | free for a public repository; the release's arm64 image builds |
| `exactdocs-gcp-runner-1` to `-5`, GCP `t2a-standard-2` VMs | ARM64, 2 vCPU, 8 GiB | the GCP bill; no Actions minutes |
| `cloudrun-<job id>`, one Cloud Run job execution per job ([below](#cloud-run-runners)) | amd64, 4 vCPU, 16 GiB (memory holds the filesystem) | the GCP bill per second of a running job; nothing while idle |

Every self-hosted job asks for `[self-hosted, linux, ARM64, exactdocs, gcp]` (the VMs) or, in
`ephemeral` mode, `[self-hosted, linux, X64, exactdocs, cloudrun]` (Cloud Run). The `gcp` label
keeps jobs off any other runner registered with the older label set, and
`packages/exactdocs/tests/ci/test_runners.py` checks that every `runs-on` uses exactly one of these
sets, that the Cloud Run set is picked only when `RUNNER_MODE` is `ephemeral`, and that no job with
service containers or a Docker step can get it.
The VMs are described in `deploy/runners/README.md`.

Which job runs where is set by one **repository variable, `RUNNER_MODE`**, that every `runs-on:`
reads. `vars` is one of the few contexts `runs-on` may use. A comment block at the top of each
workflow says what it does there.

## Which job runs where

`hybrid` applies when `RUNNER_MODE` is unset or has any other value, and is the current
setting. "self-hosted" in the table means the GCP VMs; the manual evals and benchmarks use them in
every mode. The release's eval and scans and `eval.yml` use them only in `self-hosted` mode, so a
release needs no GCP runner in `hybrid` or `ephemeral`. "Cloud Run" means the one-shot runners.

| Workflow | `hybrid` (current) | `self-hosted` | `ephemeral` |
|---|---|---|---|
| CI (`ci.yml`): lint, pytest shards, behave, coding tasks, web | every job on `ubuntu-24.04` (six pytest shards) | every job on the GCP runners (three pytest shards, two behave shards) | every job on Cloud Run (six pytest shards, three behave shards) |
| macOS (`macos.yml`), pytest and nightly report | `macos-15` and `ubuntu-24.04` | `macos-15` and `ubuntu-24.04` | `macos-15` and `ubuntu-24.04` |
| CI: **postgres** (twelve PostgreSQL scenarios, a service container, #860) | `ubuntu-24.04` | self-hosted | `ubuntu-24.04` |
| Integration (`integration.yml`) from its own manual run or a manual CI run | every job on `ubuntu-24.04` | every job on the self-hosted runner | every job on `ubuntu-24.04` |
| Integration from a release dry run: **python** (pytest, behave) | self-hosted | self-hosted | self-hosted |
| Integration from a release dry run: **image**, **image-variants**, **uvx** | `ubuntu-24.04` | self-hosted | `ubuntu-24.04` |
| Docs (`docs.yml`): **build** of a pull request | `ubuntu-24.04` | self-hosted | Cloud Run |
| Docs: **build** of a push or manual run (it is deployed), **deploy** | `ubuntu-24.04` | `ubuntu-24.04` | `ubuntu-24.04` |
| Release (`release.yml`): **eval** | `ubuntu-24.04-arm` | self-hosted | `ubuntu-24.04-arm` |
| Release: **image-scan**, arm64 legs | `ubuntu-24.04-arm`, native | self-hosted, native | `ubuntu-24.04-arm`, native |
| Release: **image-scan**, amd64 legs | `ubuntu-24.04`, native | self-hosted, cross-built ([below](#self-hosted-mode-what-changes)) | `ubuntu-24.04`, native |
| Release: **image** (the pushed builds) | `ubuntu-24.04` (amd64), `ubuntu-24.04-arm` (arm64), native | the same | the same |
| Release: **meta**, **python** (web UI and distributions), **pypi-kernel**, **pypi**, **image-publish** (index, tags, cosign), **github-release** | `ubuntu-24.04` | `ubuntu-24.04` | `ubuntu-24.04` |
| GHCR retention, `azure-search.yml` | `ubuntu-24.04` | `ubuntu-24.04` | `ubuntu-24.04` |
| Audit (`audit.yml`): **workflow-audit** (zizmor), **dependency-review** | `ubuntu-24.04` | `ubuntu-24.04` | `ubuntu-24.04` |
| `eval.yml` | `ubuntu-24.04-arm` | self-hosted | `ubuntu-24.04-arm` |
| `eval-providers.yml`, `agent-bench.yml`<br/>`pinecone.yml`, `retrieval-grid.yml` | self-hosted | self-hosted | self-hosted |

### Why the release is split that way

- Whatever reaches PyPI, ghcr.io or the GitHub Release is built and published on a fresh
  GitHub-hosted VM, in both modes ([Security](../decisions/ci-runners.md#security)). The GCP VMs
  are persistent and their runner user has passwordless sudo, so a job that once ran there could
  leave something behind for the next one.
- Those jobs use no Actions cache (uv, pnpm, the BuildKit `gha` cache): the self-hosted jobs can
  write the same caches. The image builds are uncached, so they take a few minutes per leg
  instead of about one (the v0.10.0 scans, which build the same images, took 1 to 11 minutes
  each on the 2-vCPU GCP VMs; a hosted runner has 4 vCPUs).
- Their inputs pass between jobs as job outputs, which no other job can change: the
  distributions' `sha256` list and the tag's version. Image digests still travel as artifacts,
  so **image-publish** checks each one's `version`, `revision` and `title` labels before tagging.
- The eval (a few minutes, timeout 30) and the scans only decide whether a release goes ahead.
  In `self-hosted` mode they run on the GCP runners; otherwise on GitHub-hosted runners of their
  own architecture (`ubuntu-24.04-arm`, `ubuntu-24.04`), so a release does not wait for GCP VMs
  that are not running. The full eval in `eval.yml` follows the same rule (up to 75 minutes).
- The amd64 scans need x86 to build and check natively in `hybrid`; in `self-hosted` mode they
  are cross-built.

```mermaid
flowchart LR
    gh["GitHub<br/>PR, push to main or develop, tag v*"]
    subgraph hosted ["GitHub-hosted ubuntu-24.04 (amd64), hybrid mode"]
        ci["CI (every PR and push)<br/>lint, pytest shards, behave, web"]
        integ["Integration (only when started by hand)<br/>python, image, image variants, uvx + browser e2e"]
        docs["Docs<br/>Mermaid check, zensical build --strict"]
        relh["Release, both modes: meta, python, image (amd64 here, arm64 on ubuntu-24.04-arm),<br/>pypi-kernel, pypi, image-publish, github-release; in hybrid also eval, eval.yml and image-scan (arm64 on ubuntu-24.04-arm)"]
        ret["GHCR retention, azure-search (both modes)"]
    end
    subgraph gcp ["GCP (ARM64): four self-hosted runner VMs"]
        rels["Release: integration python (dry run that asks);<br/>eval and image-scan in self-hosted mode"]
        manual["Manual: eval-providers, agent-bench,<br/>pinecone, retrieval-grid (eval in self-hosted mode)"]
    end
    gh -->|PR and push| ci
    gh -->|"manual run: CI with integration, or Integration"| integ
    relh -->|"dry run with integration"| integ
    gh -->|"docs/**, zensical.toml (PRs: any .md)"| docs
    gh -->|"tag (manual run: dry run)"| relh
    relh <--> rels
    relh -->|after each release, weekly, on demand| ret
    docs -->|"push to main, release tag, manual run"| pages["GitHub Pages"]
    relh --> pypi["PyPI (trusted publishing)"]
    relh --> ghcr["ghcr.io images (base, -ai, -local), multi-arch, signed"]
    relh --> ghrel["GitHub Release"]
    ret --> ghcr
```

In `self-hosted` mode, the current one, CI, Integration, the docs build of a pull request and the
amd64 scans run in the GCP group too. The release's build and publish jobs, the docs deploy, GHCR
retention and azure-search stay on GitHub-hosted runners.

## `self-hosted` mode, what changes

### CI and the integration jobs on ARM64

- **Pinecone Local** (`ghcr.io/pinecone-io/pinecone-index`) has only an amd64 image.
    - Its service's `image:` becomes an empty string, and a service with an empty image is not
      started ([workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax),
      `jobs.<job_id>.services.<service_id>.image`).
    - `EXACTDOCS_TEST_PINECONE_URL` is empty, so the Pinecone contract cases and scenario skip.
- **libSQL local-file cases** skip, because the `libsql` wheel is x86-only. The libSQL server cases
  still run.
- **Every other service and helper image** is published for `linux/arm64`: ParadeDB, PgBouncer,
  Qdrant, Elasticsearch, OpenSearch, Chroma, Redis, MongoDB Atlas Local, Supabase Postgres, Milvus,
  libSQL server. This was checked with `docker buildx imagetools inspect` on the pinned digests,
  2026-11-23; Weaviate's (the Docker Hub index behind `cr.weaviate.io`) on 2026-11-27.
- **The images** are built and smoke-tested for arm64. The amd64 *runtime-tools* step runs under
  QEMU (`docker/setup-qemu-action`), which only runs apt-get, git, ssh and tini.
- *Free disk space* runs on hosted runners only.

### The release's amd64 scans are cross-built

The pushed images are always built natively on GitHub-hosted runners; only the amd64 scans are
cross-built on the ARM64 runner, as the release did before #478:

- the Python stages of `deploy/Dockerfile` run natively and cross-install the venv for amd64
  (`--python-platform`);
- the default models are pulled natively;
- only the runtime stage's apt-get runs under QEMU.

Python 3.14 crashes under QEMU (#257), so nothing runs Python in the amd64 image. Its check is
`check_artifacts.py image <ref> <variant> --no-python`, which:

- measures the size with `du`;
- finds model files with `find`;
- reads the installed distributions from their `.dist-info` directories (the same names as
  `importlib.metadata`);
- **skips the `-local` default-models check** (it runs ExactDocs' own code), which the arm64 leg
  does on the same model files.

Trivy only reads the saved image, so the scan is unchanged.

### Queues and limits

- Eight runners with 2 vCPU each take one job at a time. A CI run of a pull request is eleven jobs
  (architecture debt, lint, three pytest shards, two behave shards, coding tasks, the PostgreSQL
  scenarios, web and the summary job) plus two docs jobs, so two pull requests at once already
  queue.
- The summary job, the required check `Python (ruff, ty, pytest, behave)`, always runs on
  GitHub-hosted `ubuntu-24.04` (free for a public repository): it runs no repository code, so it
  never waits for a runner after the shards have passed.
- A pytest shard takes about 20 minutes and a behave shard about 18 (timeouts 40 and 45). The
  real-providers benchmark has a 720-minute timeout, since its recorded local subset took
  3 h 22 min on 4 CPUs.
- The job limit is the self-hosted one (5 days) instead of 6 hours.
- The VMs are persistent: `_work`, the Docker cache and the BuildKit cache survive between jobs.
  Each has a 50 GB disk. When it is 80% full, the job-started hook (`deploy/runners/README.md`)
  prunes build cache and images older than 72 hours and the uv cache. If the disk is still 80% full after that, it
  removes all unused build cache and images and the Trivy cache. The v0.10.0 release's amd64 scan
  ran out of space on a VM holding a 17 GB uv cache and 19 GB of Docker data.

## Cloud Run runners

`RUNNER_MODE=ephemeral` (#756) runs CI and a pull request's docs build on one-shot runners on
Google Cloud Run, the way the Davout repository runs its Linux gate. Nothing runs between jobs: a
webhook starts one container per queued job, and the container exits when the job ends. The
sources are in `deploy/runners/cloudrun/` and `deploy/runners/cloud_run.py`.

### How it works

1. A push or a pull request starts CI. In `ephemeral` mode its jobs ask for
   `[self-hosted, linux, X64, exactdocs, cloudrun]`; a fork's pull request still asks for
   `ubuntu-24.04`.
2. GitHub sends a `workflow_job` webhook with the action `queued` to the **dispatcher**, a small
   Cloud Run service (`deploy/runners/cloudrun/dispatcher/dispatcher.py`, standard library only).
3. The dispatcher checks the `X-Hub-Signature-256` header against the webhook secret and drops
   requests without a valid signature. It ignores other events, other repositories and every job
   that asks for a label the runner lacks (the VMs' jobs among them). GitHub gives a job to any
   runner that has all of its labels, so a job that asks for only some of them (`[self-hosted]`,
   say) goes through the same checks as a `cloudrun` job.
4. It reads the job's run from the GitHub API. The run's `head_repository` must be this
   repository, so a fork's code never gets a runner, and the webhook's sender and the run's
   triggering actor must be the repository owner or an allowed actor (`dependabot[bot]` by
   default, `--allow-actor` at deploy). A refused job's run is **cancelled**: a just-in-time
   runner takes any queued job whose labels it has, so a refused job left in the queue could take
   a runner started for someone else's job.
5. It asks GitHub for a just-in-time runner configuration
   (`POST /repos/{owner}/{repo}/actions/runners/generate-jitconfig`) named `cloudrun-<job id>`.
   A redelivered webhook gets HTTP 409 for the same name and starts nothing. Once that runner
   has finished, GitHub has removed it and a redelivery starts a new one, which takes another
   queued job or stops after 10 minutes. The dispatcher does not check that the job is still
   queued: runners take any job with their labels, so the job may already be running on a
   runner started for another job, whose own job then needs this runner.
6. It starts one execution of the Cloud Run job `exactdocs-ci-runner` and passes the
   configuration in `JIT_CONFIG`. If the start fails, it deletes the runner it registered.
7. The container runs `run.sh --jitconfig` from the pinned Actions runner
   (`deploy/runners/cloudrun/runner/`). The runner takes one job, GitHub removes it, the
   container exits and billing stops. If no job reaches it within 10 minutes (the job was
   cancelled, or another runner took it), the entrypoint stops it, so a cancelled job does not
   keep a container billed until the 2-hour task timeout.

### What the runner has

- **No Docker.** Cloud Run cannot run it. One CI job needs it, *PostgreSQL scenarios* (#860), and
  runs on `ubuntu-24.04` in this mode. The others need none: the lint job runs hadolint from the
  binary in the image (copied from the same pinned `hadolint/hadolint` image the Docker path
  uses), and `test_runners.py` fails if a job with service containers or a Docker step could get
  the Cloud Run labels. Integration, the release's image scans and `eval.yml` keep their runners.
- **amd64.** Cloud Run runs x86-64 only, like GitHub-hosted `ubuntu-24.04`, so CI uses the hosted
  runners' shard counts (six pytest, three behave).
- **An empty start.** uv, Node.js and pnpm come from the setup actions, Python from uv, and the
  packages from PyPI and npm: there is no state from an earlier job. `setup-uv` restores no
  Actions cache on self-hosted runners (as on the VMs); the pnpm store still comes from the
  Actions cache.
- **Memory is the disk.** A Cloud Run container's filesystem is in memory, so the 16 GiB hold the
  checkout, the venv and the caches as well as the tests.
- **No identity.** The runner's service account has no roles, and the container gets no secret
  besides its one-job runner configuration.

### Cost

Nothing runs while no job is queued. The idle costs are Artifact Registry storage for two images
and Secret Manager for two secrets, a few cents a month. A job execution has 4 vCPU and 16 GiB and
is billed per second while it runs; see the [Cloud Run pricing](https://cloud.google.com/run/pricing)
page for the current rates and the monthly free tier. Building the runner image uses Cloud Build
on an `e2-highcpu-8` machine, only when its sources change.

### Security

- The dispatcher is reachable without Google authentication, because GitHub cannot send Google
  identity tokens. Every request must carry a valid webhook signature; the service runs with
  `--no-invoker-iam-check` rather than an `allUsers` binding, which domain-restricted sharing
  often blocks.
- Only runs whose code is in a branch of this repository get a runner, which takes write access
  (or Dependabot); a fork's pull request is refused and its run cancelled, besides choosing
  `ubuntu-24.04` in its `runs-on` and needing the maintainer's approval.
- The GitHub token and the webhook secret live in Secret Manager; only the dispatcher's service
  account can read them, besides project owners and editors. The dispatcher's account has
  `roles/run.jobsExecutorWithOverrides` on the runner job and nothing else.
- The just-in-time configuration is visible in the execution's overrides to anyone who can read
  executions in the project. It works for one runner and one job.
- Every container is new: a pull request's tests cannot be influenced by an earlier job, which the
  persistent VMs could not promise.
- Only the jobs `RUNNER_MODE` switches move; nothing that publishes or holds a write token runs
  there (`test_runners.py`).

### Owner setup

Do this once, in a project with billing enabled. The token and the webhook secret stay in the
gitignored `.env.runners` file and in Secret Manager; the script never prints them.

1. Sign in and pick the project:

    ```bash
    gcloud auth login
    gcloud config set project PROJECT_ID
    ```

2. Create a fine-grained personal access token for this repository only, with the repository
   permissions **Administration: Read and write** (runner registration) and **Actions: Read and
   write** (reading a job's run, cancelling a refused one).
3. Store the secrets; paste the token at the hidden prompt:

    ```bash
    python deploy/runners/cloud_run.py secrets --project PROJECT_ID
    ```

    It generates the webhook secret, writes `EXACTDOCS_CI_WEBHOOK_SECRET` and
    `EXACTDOCS_CI_GITHUB_TOKEN` to `.env.runners`, and creates the secrets
    `exactdocs-ci-webhook-secret` and `exactdocs-ci-github-token`. An existing secret is left
    unchanged; add a version by hand to rotate it.
4. Deploy from a checkout of `develop` or `main`:

    ```bash
    python deploy/runners/cloud_run.py deploy --project PROJECT_ID
    ```

    It enables the APIs and creates the Artifact Registry repository, a staging bucket for build
    sources and three service accounts (dispatcher, runner, image builder). Cloud Build runs as
    the builder account, so the project's default compute account needs no roles. It builds both
    images, deploys the job and the service and prints the webhook URL. Images are tagged with a
    hash of their sources, so a second run skips unchanged builds. `--region` defaults to
    `europe-west1`; `--allow-actor LOGIN` (repeatable) replaces the default `dependabot[bot]`.
5. In the repository's *Settings → Webhooks*, add a webhook: the printed payload URL, content type
   `application/json`, the value of `EXACTDOCS_CI_WEBHOOK_SECRET` from `.env.runners`, and only
   the **Workflow jobs** event.
6. Set the repository variable `RUNNER_MODE` to `ephemeral` and push a branch. `status` shows the
   last executions:

    ```bash
    python deploy/runners/cloud_run.py status --project PROJECT_ID
    ```

To go back, set `RUNNER_MODE` to `self-hosted` or `hybrid`; queued Cloud Run jobs then need a
re-run. `teardown` deletes the service, the job, the image repository, the staging bucket, the
builder's log-writer binding and the three service accounts. It leaves the two secrets, the
webhook, the token and the enabled APIs: remove those by hand (`gcloud secrets delete NAME`, the
webhook in the repository settings, the token in your GitHub settings).

```bash
python deploy/runners/cloud_run.py teardown --project PROJECT_ID
```

## Fork pull requests

- CI and Docs, the only workflows a pull request starts, choose the runner with
  `!github.event.pull_request.head.repo.fork`, so a fork's own run lands on `ubuntu-24.04`.
- A fork can edit `runs-on` in its copy of the workflow, so the expression alone is not enough.
  *Settings → Actions → General* requires approval for every external contributor's run, and
  the maintainer reads the workflow diff before approving one.
- `packages/exactdocs/tests/ci/test_runners.py` fails if a job with a write token (`id-token`,
  `packages`, `contents`, `pages`) or a publishing secret can run on a self-hosted runner, and it
  lists the jobs allowed to hold one (all on GitHub-hosted runners).
- No workflow uses `pull_request_target`. GHCR retention's `workflow_run` trigger listens only to
  the release, whose runs come from a tag or a manual run, and it checks out no code.
- The default `GITHUB_TOKEN` is read-only, and the VMs have no GCP service account.

## Switching back to GitHub-hosted runners

In *Settings → Secrets and variables → Actions → Variables*, set `RUNNER_MODE` to `hybrid` (or
delete it) and re-run the workflows. The same goes for leaving `ephemeral` when the dispatcher is
down: a job that asks for the Cloud Run labels waits for a runner that never comes. Re-runs use the variable's value at the time of the re-run.
The hard-coded self-hosted jobs (the manual evals and benchmarks other than `eval.yml`) stay on
the GCP runners, and the publishing jobs stay on GitHub-hosted runners in either mode.
