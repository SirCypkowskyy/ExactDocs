"""Sync library versions, confirm moved tags and follow queued imports."""

from collections.abc import Collection
from typing import Any

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ApiError,
    ClientError,
    printable,
)
from exactdocs.bootstrap.cli.constants import (
    CONFLICT_STATUS,
    POLL_SECONDS,
    SYNC_FAILED_STATUS,
    TAG_MOVED,
    WAIT_SECONDS,
)
from exactdocs.bootstrap.cli.library._catalog import library_path
from exactdocs.bootstrap.cli.library._errors.import_failed import ImportFailedError
from exactdocs.bootstrap.cli.library._jobs import finished, wait_for_job
from exactdocs.bootstrap.cli.library._output import dump, say, say_table, to_stderr


async def _follow(
    api: ApiClient, synced: dict[str, Any], interval: float, give_up_after: float
) -> tuple[dict[str, Any], ClientError | None]:
    """Wait for every queued import of a sync; the jobs by ref, and the first failure.

    Args:
        api: The API client.
        synced: The decoded ``SyncResult``.
        interval: Seconds between two polls of a job.
        give_up_after: Seconds to wait for each job at most.

    Returns:
        The succeeded jobs by ref, and the first import failure (``None`` when none failed).
    """
    jobs: dict[str, Any] = {}
    failure = None
    for version in synced["versions"]:
        if version["status"] != "queued":
            continue
        label = f"{synced['library_id']}@{version['ref']}"
        try:
            jobs[version["ref"]] = await wait_for_job(
                api,
                version["job_id"],
                label=label,
                progress=to_stderr,
                interval=interval,
                give_up_after=give_up_after,
            )
        except ImportFailedError as exc:
            failure = failure or exc
    return jobs, failure


async def _reimport_moved_tags(
    api: ApiClient, library: str, synced: dict[str, Any], wanted: Collection[str] | None
) -> list[dict[str, Any]]:
    """Re-import, in place in ``synced``, the tags the sync reported as ``tag_moved``.

    ``wanted`` names the tags to confirm (``None``: every moved tag). Returns the rows whose
    re-import was queued. A tag whose re-import is refused (it moved back, an import of it started
    meanwhile...) stays ``failed``, with the refusal as its code and reason.

    Args:
        api: The API client.
        library: ``owner/repo``.
        synced: The decoded ``SyncResult``; its version rows are updated in place.
        wanted: The tags to confirm, or ``None`` for every moved tag.

    Returns:
        The version rows whose re-import was queued.
    """
    path = f"{library_path(library)}/versions/reimport"
    queued = []
    for version in synced["versions"]:
        if version["status"] != "failed" or version.get("error_code") != TAG_MOVED:
            continue
        if wanted is not None and version["ref"] not in wanted:
            continue
        try:
            reimported = await api.request("POST", path, json={"ref": version["ref"]})
        except ApiError as exc:
            version.update(error_code=exc.code, error=exc.detail)
            continue
        version.update(
            status="queued",
            previous_commit_sha=reimported["previous_commit_sha"],
            commit_sha=reimported["commit_sha"],
            job_id=reimported["job_id"],
            error_code=None,
            error=None,
        )
        queued.append(version)
    return queued


async def _sync(api: ApiClient, library: str, *, confirming: str | None) -> dict[str, Any]:
    """``POST .../sync``: a 422 (the remote could not be read) is a failed sync, exit 6.

    Args:
        api: The API client.
        library: ``owner/repo``.
        confirming: The confirmation flag the user passed, named in the hint of a 409.

    Returns:
        The decoded ``SyncResult``.

    Raises:
        ApiError: The server refused the sync (a 409 with a hint when ``confirming``).
        ImportFailedError: The remote could not be read (422).
    """
    try:
        return await api.request("POST", f"{library_path(library)}/sync")
    except ApiError as exc:
        if exc.status == CONFLICT_STATUS and confirming:
            # Nothing was checked, so no moved tag was seen either: say when to confirm.
            detail = f"{exc.detail}; run the sync with {confirming} again once that import finished"
            raise ApiError(exc.status, exc.code, detail) from None
        if exc.status != SYNC_FAILED_STATUS:
            raise
        message = f"sync of {printable(library)} failed [{printable(exc.code)}]: {exc.detail}"
        raise ImportFailedError(message) from None


async def sync_library(
    api: ApiClient,
    library: str,
    *,
    confirm: bool | Collection[str] = False,
    wait: bool = False,
    as_json: bool = False,
    interval: float = POLL_SECONDS,
    give_up_after: float = WAIT_SECONDS,
) -> None:
    """``POST /libraries/{owner}/{repo}/sync``; ``--wait`` follows every queued import.

    ``confirm`` re-imports tags the sync reports as moved at their new commit
    (``POST .../versions/reimport``): ``True`` every one of them, a collection of refs only those.
    They are followed like a queued branch, and each one's old and new commit is printed. Any
    version that could not be synced (the remote could not be read, a branch or tag is gone, a tag
    moved and was not confirmed, a named tag did not move, a queued import failed) raises
    ``ImportFailedError`` naming each reason and code.

    Args:
        api: The API client.
        library: ``owner/repo``.
        confirm: Re-import moved tags: ``True`` every one, a collection of refs only those.
        wait: Follow every queued import until it ends.
        as_json: Print JSON for scripts instead of text.
        interval: Seconds between two polls of a job.
        give_up_after: Seconds to wait for each job at most.

    Raises:
        ImportFailedError: A version could not be synced.
    """
    wanted = None if confirm is True else set(confirm or ())
    flag = None if not confirm else "--confirm" if confirm is True else "--confirm-tag"
    synced = await _sync(api, library, confirming=flag)
    reimported = await _reimport_moved_tags(api, library, synced, wanted) if confirm else []
    versions = synced["versions"]
    jobs: dict[str, Any] = {}
    failure = None
    if wait:
        jobs, failure = await _follow(api, synced, interval, give_up_after)
    if as_json:
        dump({"library": synced["library_id"], "versions": versions, "jobs": jobs})
    else:
        rows = [[v["ref"], v["ref_kind"], v["status"], v["commit_sha"][:9]] for v in versions]
        say_table(["REF", "KIND", "STATUS", "COMMIT"], rows)
        for v in reimported:  # a tag that moved is news even when confirmed: say from where
            say(
                f"{v['ref']}: re-import queued, "
                f"{v['previous_commit_sha'][:9]} -> {v['commit_sha'][:9]}"
            )
        queued = sum(v["status"] == "queued" for v in versions)
        if queued and not wait:
            say(f"{queued} import(s) queued; follow them with --wait or in the web UI.")
        for ref, job in jobs.items():
            say(f"{ref}: {finished(job)}.")
    failed = [v for v in versions if v["status"] == "failed"]
    moved = {v["ref"] for v in reimported} | {
        v["ref"] for v in failed if v.get("error_code") == TAG_MOVED
    }
    unmoved = sorted((wanted or set()) - moved - {v["ref"] for v in failed})
    if failure or failed or unmoved:
        parts = [str(failure)] if failure else []
        parts += [_sync_failure(v) for v in failed]
        parts += [
            f"{printable(ref)} was not re-imported: the sync did not report it as a moved tag"
            for ref in unmoved
        ]
        if any(v.get("error_code") == TAG_MOVED for v in failed):
            parts.append(
                f"re-import moved tags at their new commit with "
                f"`exactdocs sync {printable(library)} --confirm`"
            )
        raise ImportFailedError("; ".join(parts))


def _sync_failure(version: dict[str, Any]) -> str:
    """Say why one version of a sync failed.

    Args:
        version: The failed version row of a ``SyncResult``.

    Returns:
        ``sync of <ref> failed [<code>]: <reason>``.
    """
    code = f" [{printable(version['error_code'])}]" if version.get("error_code") else ""
    reason = printable(version.get("error") or "see the jobs")
    return f"sync of {printable(version['ref'])} failed{code}: {reason}"
