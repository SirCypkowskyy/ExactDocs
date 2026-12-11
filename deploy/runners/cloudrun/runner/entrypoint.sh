#!/bin/sh
# Run exactly one workflow job with the just-in-time configuration from the dispatcher.
#
# A job can be cancelled (or taken by another runner) before this runner connects; the runner
# would then wait for a job until the Cloud Run task timeout, billed all along. If no job has
# started after RUNNER_IDLE_TIMEOUT seconds (default 600), stop it and exit.
set -eu
if [ -z "${JIT_CONFIG:-}" ]; then
  echo "JIT_CONFIG is not set" >&2
  exit 2
fi
config="$JIT_CONFIG"
unset JIT_CONFIG
idle="${RUNNER_IDLE_TIMEOUT:-600}"
poll="${RUNNER_POLL_SECONDS:-5}"

cd "${RUNNER_DIR:-/opt/actions-runner}"
./run.sh --jitconfig "$config" &
runner=$!
waited=0
# The runner starts a Worker process for its job, which writes _diag/Worker_*.log.
while kill -0 "$runner" 2>/dev/null; do
  if [ -n "$(find _diag -maxdepth 1 -name 'Worker_*' 2>/dev/null)" ]; then
    break
  fi
  if [ "$waited" -ge "$idle" ]; then
    echo "No job reached this runner within ${idle}s; stopping it." >&2
    kill -TERM "$runner" 2>/dev/null || true
    wait "$runner" || true
    exit 0
  fi
  sleep "$poll"
  waited=$((waited + poll))
done
wait "$runner"
