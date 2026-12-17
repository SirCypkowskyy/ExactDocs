"""Poll import jobs, report completion and cancel queued work."""

import asyncio
import sys
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ApiError,
    ClientError,
    printable,
)
from exactdocs.bootstrap.cli.constants import (
    POLL_RETRIES,
    POLL_SECONDS,
    WAIT_SECONDS,
)
from exactdocs.bootstrap.cli.library._errors.import_failed import ImportFailedError
from exactdocs.bootstrap.cli.library._output import dump, say


async def _poll(api: ApiClient, job_id: str, interval: float) -> dict[str, Any]:
    """Fetch a job; retry a few times when the server or network hiccups.

    Args:
        api: The API client.
        job_id: The job.
        interval: Seconds to wait before a retry.

    Returns:
        The decoded ``Job``.

    Raises:
        ImportFailedError: The job could not be fetched: a client error, or more than
            ``POLL_RETRIES`` failures.
    """
    failures = 0
    while True:
        try:
            return await api.request("GET", f"/jobs/{quote(job_id, safe='')}")
        except ApiError as exc:
            transient = exc.status >= 500  # ruff: ignore[magic-value-comparison]
            failures += 1
            if not transient or failures > POLL_RETRIES:
                message = f"lost track of job {job_id} ({exc}); it may still be running"
                raise ImportFailedError(message) from None
        except ClientError as exc:
            failures += 1
            if failures > POLL_RETRIES:
                message = f"lost track of job {job_id} ({exc}); it may still be running"
                raise ImportFailedError(message) from None
        await asyncio.sleep(interval)


async def wait_for_job(
    api: ApiClient,
    job_id: str,
    *,
    label: str,
    progress: Callable[[str], None] | None = None,
    interval: float = POLL_SECONDS,
    give_up_after: float = WAIT_SECONDS,
) -> dict[str, Any]:
    """Poll a job until it ends; report each change of state or count. Failure raises.

    Gives up after ``give_up_after`` seconds (the job goes on in the server) and says so when
    interrupted: the CLI only watches, it never owns the import.

    Args:
        api: The API client.
        job_id: The job.
        label: What the job imports, for the messages.
        progress: Called with a line on each change of state or count; nothing when ``None``.
        interval: Seconds between two polls.
        give_up_after: Seconds to wait at most.

    Returns:
        The succeeded ``Job``.

    Raises:
        CancelledError: The wait was cancelled (the job keeps running).
        KeyboardInterrupt: The user interrupted the wait (the job keeps running).
    """
    try:
        return await _watch(api, job_id, label, progress, interval, give_up_after)
    except asyncio.CancelledError, KeyboardInterrupt:
        sys.stderr.write(f"stopped waiting; job {job_id} keeps running on the server\n")
        raise


async def _watch(
    api: ApiClient,
    job_id: str,
    label: str,
    progress: Callable[[str], None] | None,
    interval: float,
    give_up_after: float,
) -> dict[str, Any]:
    """Poll a job until it ends, reporting progress (``wait_for_job`` without the interrupt).

    Args:
        api: The API client.
        job_id: The job.
        label: What the job imports, for the messages.
        progress: Called with a line on each change of state or count; nothing when ``None``.
        interval: Seconds between two polls.
        give_up_after: Seconds to wait at most.

    Returns:
        The succeeded ``Job``.

    Raises:
        ImportFailedError: The job failed, or did not end within ``give_up_after`` seconds.
        ClientError: The job is in a state this client does not know.
    """
    shown = None
    deadline = time.monotonic() + give_up_after
    while True:
        job = await _poll(api, job_id, interval)
        seen = (job["state"], job["done"], job["total"])
        if progress and seen != shown:
            counted = f" {job['done']}/{job['total']} files" if job["total"] else ""
            progress(f"{label}: {job['state']}{counted}")
            shown = seen
        if job["state"] == "succeeded":
            return job
        if job["state"] == "failed":
            reason = job.get("error") or "no reason recorded"
            code = f" [{printable(job['error_code'])}]" if job.get("error_code") else ""
            message = f"importing {label} failed{code}: {printable(reason)} (job {job_id})"
            raise ImportFailedError(message)
        if job["state"] == "cancelled":
            who = f" by {printable(job['cancelled_by'])}" if job.get("cancelled_by") else ""
            message = f"importing {label} was cancelled{who} (job {job_id})"
            raise ImportFailedError(message)
        if job["state"] not in {"queued", "running"}:
            message = f"job {job_id} is in the unknown state {printable(str(job['state']))!r}"
            raise ClientError(message)
        if time.monotonic() >= deadline:
            message = (
                f"still not done after {give_up_after:g} seconds; job {job_id} keeps running on "
                "the server (see it in the web UI)"
            )
            raise ImportFailedError(message)
        await asyncio.sleep(interval)


def finished(job: dict[str, Any]) -> str:
    """Summarize a succeeded import.

    Args:
        job: The decoded ``Job``.

    Returns:
        How many files were imported, and skipped if any.
    """
    skipped = sum(1 for p in job["problems"] if p["is_skip"])
    return f"imported {job['done']} files" + (f", skipped {skipped}" if skipped else "")


async def cancel_job(api: ApiClient, job_id: str, *, as_json: bool = False) -> None:
    """``POST /jobs/{id}/cancel``: a queued job is cancelled, a running one stops at its next step.

    Args:
        api: The API client.
        job_id: The job's ID.
        as_json: Print JSON for scripts instead of text.
    """
    job = await api.request("POST", f"/jobs/{quote(job_id, safe='')}/cancel")
    if as_json:
        dump(job)
        return
    what = f"{job['kind']} job {job['id']} of {job['library']}"
    if job["version"]:
        what += f" {printable(job['version'])}"
    if job["state"] == "cancelled":
        say(f"Cancelled the {what}.")
    else:
        say(f"Cancelling the {what}: it stops after the step it is running.")
