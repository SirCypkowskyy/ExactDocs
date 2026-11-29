#!/usr/bin/env bash
# Runs on a self-hosted runner VM before every job (ACTIONS_RUNNER_HOOK_JOB_STARTED; see
# deploy/runners/README.md). A runner takes one job at a time, so whatever Docker holds now is left by a
# job that ended without its own cleanup (cancelled, its runner lost, the disk full): its service
# containers, `exactdocs-supabase-<run>`, a release's buildx builders and their state. Remove it.
# When the disk is FULL_PERCENT full or more, also prune build cache and images older than KEEP and
# the runner's uv cache (`uv cache prune --ci`); if that is not enough, all unused build cache and
# images and the Trivy cache. No job is running, so deleting caches here is safe. Named volumes
# (exactdocs-ci-data) stay. Never fails the job.
set -u
FULL_PERCENT=${FULL_PERCENT:-80}
KEEP=${KEEP:-72h}
RUNNER_HOME=${RUNNER_HOME:-/home/runner}
TOOL_CACHE=${TOOL_CACHE:-/opt/actions-runner/_work/_tool}

used() { df --output=pcent / | tail -1 | tr -dc 0-9; }
avail_mb() { df --output=avail -BM / | tail -1 | tr -dc 0-9; }
# Runs a cleanup command quietly and logs how much it freed.
freed() {
  local label=$1 before
  shift
  before=$(avail_mb)
  "$@" >/dev/null 2>&1
  echo "  $label: freed $(($(avail_mb) - before)) MB"
}
# shellcheck disable=SC2329 # called through freed
prune_uv() {
  # setup-uv puts uv in the tool cache, not on root's PATH.
  local uv f
  uv=$(command -v uv)
  for f in "$TOOL_CACHE"/uv/*/*/uv; do [ -n "$uv" ] || [ ! -x "$f" ] || uv=$f; done
  if [ -n "$uv" ]; then
    # runuser keeps root's HOME and cwd, whose uv.toml the runner cannot read: read no config.
    (cd / && runuser -u runner -- env HOME="$RUNNER_HOME" UV_CACHE_DIR="$RUNNER_HOME/.cache/uv" \
      "$uv" --no-config cache prune --ci)
  else
    rm -rf "$RUNNER_HOME/.cache/uv"
  fi
}

containers=$(docker ps -aq)
if [ -n "$containers" ]; then
  echo "removing $(wc -w <<<"$containers") container(s) left by earlier jobs:"
  docker ps -a --format '  {{.Names}} ({{.Image}}, {{.Status}})'
  # shellcheck disable=SC2086 # one argument per container id
  docker rm -f $containers >/dev/null
fi
docker volume ls -q --filter name=buildx_buildkit_ | xargs -r docker volume rm >/dev/null
docker volume prune -f >/dev/null # anonymous volumes only

if [ "$(used)" -ge "$FULL_PERCENT" ]; then
  echo "disk $(used)% full: pruning build cache and images older than $KEEP, uv cache"
  freed "build cache" docker builder prune -af --filter "until=$KEEP"
  freed "images" docker image prune -af --filter "until=$KEEP"
  freed "uv cache" prune_uv
fi
if [ "$(used)" -ge "$FULL_PERCENT" ]; then
  echo "disk $(used)% full: pruning all unused build cache and images, Trivy cache"
  freed "build cache" docker builder prune -af
  freed "images" docker image prune -af
  freed "trivy cache" rm -rf "$RUNNER_HOME/.cache/trivy"
fi
df -h / | tail -1
exit 0
