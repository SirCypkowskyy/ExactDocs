# One-shot GitHub Actions runner for the Docker-free jobs (docs/releasing/runners.md
# "Cloud Run runners"). It takes one job through a just-in-time configuration and exits.
# uv, Node.js and pnpm come from the workflows' setup actions, as on GitHub-hosted runners.
# packages/exactdocs/tests/ci/test_cloud_run_runner.py checks the pins below.
# CI's lint job runs hadolint without Docker here: the binary of the image ci.yml pins.
FROM hadolint/hadolint:v2.16.1@sha256:e34c5043282e5d76212d5aff8e0cf002fb9348d6ccf19bd487b4a4675a16ff6d AS hadolint

FROM ubuntu:24.04@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391

ARG RUNNER_VERSION=2.338.2
ARG RUNNER_SHA256=baebf204307bac6193480852732f0aba2ae97b6c5597c244f4d5558390147c40

ENV DEBIAN_FRONTEND=noninteractive

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# What the CI jobs call besides their setup actions: git, python3 (deploy/behave_shards.py), jq,
# a compiler for a source-only wheel, zstd for the Actions cache, and ssh-keygen, which the
# deploy key checks call (tests/bootstrap/test_secret_box.py, tests/ingestion/test_credentials.py).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential ca-certificates curl git jq openssh-client python3 unzip xz-utils zstd \
 && rm -rf /var/lib/apt/lists/*

COPY --from=hadolint /bin/hadolint /usr/local/bin/hadolint

RUN useradd --create-home runner \
 && mkdir /opt/actions-runner \
 && curl -fsSLo /tmp/runner.tar.gz "https://github.com/actions/runner/releases/download/v${RUNNER_VERSION}/actions-runner-linux-x64-${RUNNER_VERSION}.tar.gz" \
 && echo "${RUNNER_SHA256}  /tmp/runner.tar.gz" | sha256sum -c - \
 && tar -xzf /tmp/runner.tar.gz -C /opt/actions-runner \
 && rm /tmp/runner.tar.gz \
 && /opt/actions-runner/bin/installdependencies.sh \
 && rm -rf /var/lib/apt/lists/* \
 && chown -R runner:runner /opt/actions-runner

COPY entrypoint.sh /opt/actions-runner/entrypoint.sh
RUN chmod 755 /opt/actions-runner/entrypoint.sh

# Cloud Run runs the image as this named user; nothing here checks a numeric UID (DL3066).
# hadolint ignore=DL3066
USER runner
WORKDIR /home/runner
ENTRYPOINT ["/opt/actions-runner/entrypoint.sh"]
