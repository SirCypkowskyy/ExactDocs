# CI/CD and runners

!!! abstract "TL;DR"
    - CI runs on our four GCP self-hosted runners (ARM64, 2 vCPU and 8 GiB each), labelled
      `[self-hosted, linux, ARM64, exactdocs, gcp]`. The decision is in
      [CI runs on our GCP self-hosted runners](../decisions/ci-runners.md).
    - The repository variable `RUNNER_MODE` is `self-hosted`, so every job of a trusted run goes
      to them, except the publishing ones. `hybrid` (any other value, or unset) moves CI, the
      docs and the release's amd64 scans back to GitHub-hosted `ubuntu-24.04`.
    - Every job that publishes, builds what is published, or holds a token that could (OIDC,
      `packages: write`, `contents: write`, `pages: write`) runs on a fresh GitHub-hosted VM in
      both modes: the release's build and publish jobs, the docs deploy, GHCR retention and the
      Azure contract suites.
    - A pull request from a fork always runs on GitHub-hosted `ubuntu-24.04`, whatever
      `RUNNER_MODE` says, and only after the maintainer approves the run.

## The runners

| Runner | Architecture | Cost |
|---|---|---|
| GitHub-hosted `ubuntu-24.04` | amd64 | free for a public repository (standard runners do not use the plan's included minutes) |
| GitHub-hosted `ubuntu-24.04-arm` | ARM64 | free for a public repository; the release's arm64 image builds |
| `exactdocs-gcp-runner-1` to `-5`, GCP `t2a-standard-2` VMs | ARM64, 2 vCPU, 8 GiB | the GCP bill; no Actions minutes |

Every self-hosted job asks for `[self-hosted, linux, ARM64, exactdocs, gcp]`. The `gcp` label
keeps jobs off any other runner registered with the older label set, and
`packages/exactdocs/tests/ci/test_runners.py` checks that every `runs-on` uses exactly this set.
The VMs are described in `deploy/runners/README.md`.

Which job runs where is set by one **repository variable, `RUNNER_MODE`**, that every `runs-on:`
reads. `vars` is one of the few contexts `runs-on` may use. A comment block at the top of each
workflow says what it does there.

## Which job runs where

`hybrid` applies when `RUNNER_MODE` is unset or has any other value. `self-hosted` is the
current setting. "self-hosted" in the table means the GCP runners; the release's eval and arm64
scans, the evals and the benchmarks use them in both modes.

| Workflow | `hybrid` | `self-hosted` (current) |
|---|---|---|
| CI (`ci.yml`): lint, pytest shards, behave, web | every job on `ubuntu-24.04` (six pytest shards) | every job on the GCP runners (three pytest shards, two behave shards) |
| Integration (`integration.yml`) from its own manual run or a manual CI run | every job on `ubuntu-24.04` | every job on the self-hosted runner |
| Integration from a release dry run: **python** (pytest, behave) | self-hosted | self-hosted |
| Integration from a release dry run: **image**, **image-variants**, **uvx** | `ubuntu-24.04` | self-hosted |
| Docs (`docs.yml`): **build** of a pull request | `ubuntu-24.04` | self-hosted |
| Docs: **build** of a push or manual run (it is deployed), **deploy** | `ubuntu-24.04` | `ubuntu-24.04` |
| Release (`release.yml`): **eval** | self-hosted | self-hosted |
| Release: **image-scan**, arm64 legs | self-hosted, native | self-hosted, native |
| Release: **image-scan**, amd64 legs | `ubuntu-24.04`, native | self-hosted, cross-built ([below](#self-hosted-mode-what-changes)) |
| Release: **image** (the pushed builds) | `ubuntu-24.04` (amd64), `ubuntu-24.04-arm` (arm64), native | the same |
| Release: **meta**, **python** (web UI and distributions), **pypi-kernel**, **pypi**, **image-publish** (index, tags, cosign), **github-release** | `ubuntu-24.04` | `ubuntu-24.04` |
| GHCR retention, `azure-search.yml` | `ubuntu-24.04` | `ubuntu-24.04` |
| `eval.yml`, `eval-providers.yml`, `agent-bench.yml`<br/>`pinecone.yml`, `retrieval-grid.yml` | self-hosted | self-hosted |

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
- The eval (a few minutes, timeout 30) and the scans only decide whether a release goes ahead, so
  they stay on the self-hosted runners. The full eval in `eval.yml` runs there too (up to 75
  minutes).
- The amd64 scans need x86 to build and check natively in `hybrid`; in `self-hosted` mode they
  are cross-built.

```mermaid
flowchart LR
    gh["GitHub<br/>PR, push to main or develop, tag v*"]
    subgraph hosted ["GitHub-hosted ubuntu-24.04 (amd64), hybrid mode"]
        ci["CI (every PR and push)<br/>lint, pytest shards, behave, web"]
        integ["Integration (only when started by hand)<br/>python, image, image variants, uvx + browser e2e"]
        docs["Docs<br/>Mermaid check, zensical build --strict"]
        relh["Release, both modes: meta, python, image (amd64 here, arm64 on ubuntu-24.04-arm),<br/>pypi-kernel, pypi, image-publish, github-release; amd64 image-scan in hybrid"]
        ret["GHCR retention, azure-search (both modes)"]
    end
    subgraph gcp ["GCP (ARM64): four self-hosted runner VMs"]
        rels["Release: eval, arm64 image-scan,<br/>integration python (dry run that asks)"]
        manual["Manual: eval, eval-providers, agent-bench,<br/>pinecone, retrieval-grid"]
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

- Eight runners with 2 vCPU each take one job at a time. A CI run of a pull request is nine jobs
  (lint, three pytest shards, two behave shards, coding tasks, web and the summary job) plus
  two docs jobs, so two pull requests at once already queue.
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
delete it) and re-run the workflows. Re-runs use the variable's value at the time of the re-run.
The hard-coded self-hosted jobs (the release's eval and arm64 scans, the evals and benchmarks)
stay on the GCP runners, and the publishing jobs stay on GitHub-hosted runners in either mode.
