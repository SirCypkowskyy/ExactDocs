# CI runs on our GCP self-hosted runners

!!! abstract "TL;DR"
    - CI runs on four GCP VMs registered as self-hosted runners, and every self-hosted job asks
      for `[self-hosted, linux, ARM64, exactdocs, gcp]`. The runner on the maintainer's
      workstation gets no job.
    - `RUNNER_MODE` stays, set to `self-hosted`. `hybrid` is the way back to GitHub-hosted
      runners.
    - A pull request from a fork never reaches these VMs: it runs on GitHub-hosted
      `ubuntu-24.04`, and only after the maintainer approves the run.
    - Nothing that publishes runs on them: the release's build and publish jobs, the docs deploy,
      GHCR retention and the Azure contract suites run on fresh GitHub-hosted VMs in both modes.
    - The VMs are persistent, so a job can see what an earlier one left. That still reaches the
      release's gates (eval, scans), not what it publishes.
    - Since #756, `RUNNER_MODE=ephemeral` runs CI's jobs and a pull request's docs build on
      one-shot Cloud Run runners instead: a fresh container per job, nothing running between
      jobs ([Cloud Run runners](../releasing/runners.md#cloud-run-runners)). The Docker jobs
      keep the VMs or GitHub-hosted runners.

| | |
|---|---|
| **Status** | Accepted, 2026-11-26; publishing moved to GitHub-hosted runners 2026-11-29; Cloud Run runners for the Docker-free jobs added 2026-12-06 (#756) |
| **Scope** | Every workflow in `.github/workflows/`; the layout is in [CI/CD and runners](../releasing/runners.md) |
| **Issue** | Refs #533; replaces the hosted-only plan of #537 |
| **Decided by** | The owner, 2026-11-26 |

## Context

- The repository is public.
- The account's GitHub-hosted Actions minutes for this month are used up. #537 would have moved
  every job to GitHub-hosted runners, and it was not merged.
- Five ARM64 VMs on GCP are already provisioned with Terraform and registered to this
  repository: `exactdocs-gcp-runner-1` to `-5`, `t2a-standard-2` (2 vCPU, 8 GiB). Their labels
  are `self-hosted, Linux, ARM64, exactdocs, gcp`. They have no GCP service account.
- One older runner, an LXD VM on the maintainer's workstation, is still registered with
  `self-hosted, Linux, ARM64, exactdocs`. It sits on a home network, and jobs that asked for the
  old label set could land on it.
- A `pull_request` run takes its workflow file from the pull request, so a fork can point a job
  at any label.
- GitHub's billing docs say standard GitHub-hosted runners in a public repository are free and do
  not reduce the included usage. The fork fallback below relies on that.

## Decision

- **Every self-hosted `runs-on` asks for `[self-hosted, linux, ARM64, exactdocs, gcp]`.** That
  covers the 11 hard-coded jobs and the 11 that `RUNNER_MODE` switches. The label set is written
  out in each job, because a workflow cannot share a value across files: `runs-on` may read only
  `github`, `needs`, `strategy`, `matrix`, `vars` and `inputs`, and YAML anchors work within one
  file. `packages/exactdocs/tests/ci/test_runners.py` holds the one definition and fails on any
  `runs-on` that differs.
- **`RUNNER_MODE` stays, and is `self-hosted`.** Every job of a trusted run goes to the GCP
  runners, except the publishing jobs below. Setting it to `hybrid` (or deleting it) moves CI,
  the docs and the release's amd64 scans back to `ubuntu-24.04` without a code change, for
  example when the VMs are down.
- **Publishing always runs on GitHub-hosted runners** (2026-11-29), see [Security](#security).
- **The amd64 scans stay on ARM64** as `self-hosted` mode already did them. The release
  cross-builds the amd64 scan legs, with QEMU only for the runtime stage's `apt-get`, and checks
  them with `check_artifacts.py --no-python`. CI and the integration jobs skip the amd64-only
  Pinecone Local and libSQL local-file cases. Using hosted amd64 runners for those legs was not
  chosen, since it depends on the hosted quota again.
- **Shards for 2-vCPU runners.** In `self-hosted` mode CI runs pytest in three shards and
  behave in two, about 20 and 18 minutes each on these VMs (one behave shard took 35 minutes,
  against a 45-minute timeout). The real-providers benchmark gets a 720-minute timeout, since its
  recorded local subset took 3 h 22 min on 4 CPUs.
- **The required Python check runs GitHub-hosted.** It only reads its `needs` results and the
  shards' coverage, and on a self-hosted runner it sat in the queue after every shard had passed
  (#652). Standard hosted runners are free for a public repository.

## Security

### Publishing on fresh GitHub-hosted VMs

Every job that publishes, builds what is published, or holds a token that could, runs on a
GitHub-hosted runner whatever `RUNNER_MODE` says. Each such job gets a new VM that is thrown away
afterwards, and standard hosted runners (`ubuntu-24.04`, `ubuntu-24.04-arm`) are free for a public
repository.

- **Release:** `meta` (tag check, version), `python` (web UI and distributions in one job),
  `pypi-kernel` and `pypi` (PyPI OIDC), `image` (the six pushes by digest, `packages: write`;
  amd64 on `ubuntu-24.04`, arm64 natively on `ubuntu-24.04-arm`), `image-publish` (index, tags,
  cosign OIDC) and `github-release` (`contents: write`).
- **Elsewhere:** the docs deploy (Pages OIDC) and the build it deploys, GHCR retention
  (`packages: write`) and `azure-search.yml` (an OIDC token Entra ID trusts, and the service's
  key).
- **No cache from the self-hosted side.** Those jobs restore no uv, pnpm or BuildKit `gha` cache,
  since a self-hosted job can write the same entries. The pushed images are built again without
  the scan's cache: a few minutes per leg instead of about one.
- **Checked inputs.** An artifact can be replaced by any job of the same run, the self-hosted
  ones included; a job output cannot. The PyPI and GitHub Release jobs compare the downloaded
  files with `python`'s `sha256` output, and `image-publish` checks each digest's `version`,
  `revision` and `title` labels before tagging it. The GCP jobs have no `packages: write`, so
  they cannot push an image of their own.
- `packages/exactdocs/tests/ci/test_runners.py` lists these jobs and fails if any job with a write
  token (`id-token`, `packages`, `contents`, `pages`) or a publishing secret can run on a
  self-hosted label.

PyPI's trusted publishers name the repository, the workflow file (`release.yml`) and the
environment (`pypi`, `pypi-exactdocs`), not a runner, so they needed no change.

### Remaining risk

- **The gates still run on the GCP VMs.** A compromised VM could make the eval or a scan pass,
  or fail, but cannot change what is published. The approval on the `pypi` environments is the
  human check.
- **State still survives between the other jobs**, CI included, so a pull request's tests can
  be influenced by an earlier job on the same VM. Ephemeral runners remove that.
- **Model and API secrets** of the evals and benchmarks (`EVAL_PROVIDER_API_KEY`, the bench
  keys, `PINECONE_API_KEY`) are still used on the VMs. They can spend money but publish nothing.

### Other measures

- **Fork pull requests stay off the VMs.** The CI and Docs jobs pick `ubuntu-24.04` when
  `github.event.pull_request.head.repo.fork` is true; the Audit jobs, which run no repository code,
  are always on `ubuntu-24.04`. No other workflow runs on a pull request. One CI job,
  *Coding tasks*, lacked that check and has it now. The test checks every job of a workflow with
  a `pull_request` trigger.
- **Approval for all external contributors** (*Settings → Actions → General*). A fork can still
  edit `runs-on` in its copy, so the maintainer reads the workflow diff before approving a run.
- **No `pull_request_target`.** The one `workflow_run` trigger (GHCR retention) listens to the
  release, which runs from a tag or a manual run, and it checks out no code.
- **Read-only `GITHUB_TOKEN` by default.** Jobs that need more ask for it.
- **The workflows are audited.** `audit.yml` runs [zizmor](https://docs.zizmor.sh/) on every
  pull request (#784), with the repository-wide ignores in `.github/zizmor.yml`; how to handle a
  finding is in [Fast and integration tests](../releasing/tests.md#the-fast-checks).
- **No GCP identity on the VMs.** A job that takes over a VM gets no credentials for the GCP
  project.

## Considered options

- **GitHub-hosted runners only (#537).** Rejected by the owner while the hosted minutes are used
  up. It stays available through `RUNNER_MODE=hybrid`.
- **Keep the LXD runners on the workstation.** Rejected: they sit on a home network next to other
  services, and the GCP VMs replace them. The `gcp` label keeps jobs off the one still
  registered, and `create-vms.sh` and `register.sh` are removed from `deploy/runners/`.
- **Ephemeral, autoscaled runners** (a fresh VM or container per job). Not now: the persistent
  VMs exist and work. This is the follow-up below.

## Consequences

- **State survives between jobs.** `_work`, the Docker cache and the BuildKit cache stay on a VM,
  and the runner user has passwordless sudo. A job can see or change what the next job on the
  same VM runs with. Since 2026-11-29 that no longer includes the release's build and publish
  jobs or any OIDC token. The job-started hook in `deploy/runners/` removes leftover containers and is
  installed on every GCP VM.
- **Capacity is 4 × 2 vCPU** since 28 November 2026 (five VMs at first, eight from 27 November,
  one for a few hours on 28 November to save cost, then four). One pull request's CI is nine jobs
  plus two for the docs, so a second pull request queues behind the first. A self-hosted job can run up to 5 days.
- **The arm64 numbers stay comparable.** The recorded benchmark runs were Linux aarch64, as are
  these VMs, though with 2 CPUs instead of 4.
- **Follow-up, done for the Docker-free jobs (#756):** one-shot Cloud Run runners, started per
  job by a webhook and deregistered after it, remove the shared state from CI and a pull request's
  docs build in `ephemeral` mode. The jobs that need Docker (Integration, the release's eval and
  image scans, `eval.yml`) still use the VMs or GitHub-hosted runners; one fresh VM per job for
  them is the next step.
