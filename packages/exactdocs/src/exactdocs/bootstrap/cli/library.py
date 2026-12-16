"""What the library, docs and token commands do through ``ApiClient``, and how they print it.

Kept apart from ``commands.py`` so the work can be tested against an in-process server. Everything a
server (or a repository) sends is untrusted: human output goes through ``printable``, and JSON
output is ``json.dumps`` with its default ASCII escaping, so no control character reaches a
terminal either way.

Exit codes (``exit_code``): 0 done, 1 other failure, 2 usage or a rejected input, 3 not found,
4 conflict (an import is running, the library exists), 5 not signed in or refused, 6 an import
or a sync failed.
"""

import asyncio
import json
import os
import stat
import sys
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml
from pydantic import ValidationError

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ApiError,
    ClientError,
    ClientTimeoutError,
    printable,
    printable_text,
)
from exactdocs.bootstrap.cli.constants import (
    CONFLICT_STATUS,
    EXIT_AUTH,
    EXIT_CONFLICT,
    EXIT_FAILED,
    EXIT_IMPORT,
    EXIT_NOT_FOUND,
    EXIT_USAGE,
    LIBRARY_ID,
    MAX_REFS_SHOWN,
    MAX_SECRET_BYTES,
    MAX_SOURCES_BYTES,
    PAGE,
    POLL_RETRIES,
    POLL_SECONDS,
    PRIVATE_NOTE,
    SOURCES_EXPORT_HEADER,
    SOURCES_SECONDS_PER_LIBRARY,
    SYNC_FAILED_STATUS,
    TAG_MOVED,
    TIMEOUT_SECONDS,
    UNFINISHED_IMPORTS,
    WAIT_SECONDS,
    YAML_12_PLAIN_SCALAR,
)
from exactdocs.ingestion.constants import DEFAULT_MAX_SECTION_CHARS, MAX_SOURCE_REFS, MAX_SOURCES
from exactdocs.ingestion.dtos import SourceLibrary
from exactdocs.ingestion.errors import InvalidRepositoryUrlError
from exactdocs.ingestion.models import RepositoryUrl


class ImportFailedError(ClientError):
    """An import job (or a sync) ended badly; the library itself is fine."""


class UsageError(ClientError):
    """The command line asks for something that cannot work; nothing was sent."""


def exit_code(error: ClientError) -> int:
    """Map a failure to the process exit status.

    Args:
        error: The failure.

    Returns:
        The exit status (``EXIT_*``): by kind, and for an API error by its HTTP status.
    """
    if isinstance(error, ImportFailedError):
        return EXIT_IMPORT
    if isinstance(error, UsageError):
        return EXIT_USAGE
    if isinstance(error, ApiError):
        by_status = {
            401: EXIT_AUTH,
            403: EXIT_AUTH,
            404: EXIT_NOT_FOUND,
            409: EXIT_CONFLICT,
            400: EXIT_USAGE,
            422: EXIT_USAGE,
        }
        return by_status.get(error.status, EXIT_FAILED)
    return EXIT_FAILED


def dump(data: object) -> None:
    """Print ``data`` as JSON for scripts.

    Args:
        data: Anything ``json.dumps`` takes.
    """
    sys.stdout.write(json.dumps(data, indent=2) + "\n")


def say(text: str) -> None:
    """Print one line of human output.

    Args:
        text: The line, made printable first.
    """
    sys.stdout.write(printable(text) + "\n")


def table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Render left-aligned columns; cells are made printable first.

    Args:
        headers: The column headers.
        rows: The rows, one cell per header.

    Returns:
        The table's lines, without trailing spaces.
    """
    cells = [[printable(c) for c in row] for row in [headers, *rows]]
    widths = [max(len(row[i]) for row in cells) for i in range(len(headers))]
    return "\n".join(
        "  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() for row in cells
    )


def say_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    """Print a table, one line per row.

    Not through ``say``: it drops every control character, the newlines between the rows too
    (#423). ``table`` has already made each cell printable.

    Args:
        headers: The column headers.
        rows: The rows, one cell per header.
    """
    sys.stdout.write(table(headers, rows) + "\n")


def split_target(target: str) -> tuple[str, str | None]:
    """Split ``owner/repo`` or ``/owner/repo/ref`` (a ref may hold slashes) into library and ref.

    Args:
        target: The library or version as typed.

    Returns:
        ``owner/repo`` and the ref, or ``None`` when there is none.

    Raises:
        UsageError: The target has no owner or no repository.
    """
    owner, _, rest = target.strip().strip("/").partition("/")
    repo, _, ref = rest.partition("/")
    if not owner or not repo:
        message = f"{printable(target)!r} is not a library; use /owner/repo or /owner/repo/ref"
        raise UsageError(message)
    return f"{owner}/{repo}", ref or None


def _library_path(library: str) -> str:
    """Return a library's API path.

    Args:
        library: ``owner/repo`` as typed.

    Returns:
        ``/libraries/<owner>/<repo>``, each part URL-quoted.

    Raises:
        UsageError: The target is not a library, or names a version.
    """
    name, ref = split_target(library)
    if ref:
        message = f"expected a library (/owner/repo), not a version: {printable(library)!r}"
        raise UsageError(message)
    owner, repo = name.split("/")
    return f"/libraries/{quote(owner, safe='')}/{quote(repo, safe='')}"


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


def _read_capped(path: str, cap: int = MAX_SECRET_BYTES, *, secret: bool = True) -> bytes:
    """Return the file's bytes (one more than the cap if it is longer); refuse non-regular files.

    Args:
        path: The file.
        cap: The most bytes it may have.
        secret: Warn when others can read it.

    Returns:
        At most ``cap + 1`` bytes.

    Raises:
        UsageError: It is not a regular file.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)  # a FIFO must not block us
    with os.fdopen(descriptor, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            message = f"{printable(path)} is not a regular file"
            raise UsageError(message)
        if secret and os.name == "posix" and info.st_mode & 0o077:
            to_stderr(f"warning: {printable(path)} is readable by others; run chmod 600")
        return handle.read(cap + 1)


def read_secret(path: str) -> str:
    """Read a token or key file; refuse what cannot be one, warn when others can read it.

    The content never appears in a message. A file over the cap is refused, not cut off.

    Args:
        path: The file.

    Returns:
        Its text.

    Raises:
        UsageError: It cannot be read, is not UTF-8, is over ``MAX_SECRET_BYTES`` or is blank.
    """
    try:
        data = _read_capped(path)
        text = data.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        message = f"cannot read {printable(path)} ({exc.__class__.__name__})"
        raise UsageError(message) from None
    if len(data) > MAX_SECRET_BYTES:
        message = f"{printable(path)} is over {MAX_SECRET_BYTES // 1024} KB: not a token or key"
        raise UsageError(message)
    if not text.strip():
        message = f"{printable(path)} is empty"
        raise UsageError(message)
    return text


def to_stderr(line: str) -> None:
    """Progress goes to stderr so ``--json`` output on stdout stays parseable.

    Args:
        line: The line, made printable first.
    """
    sys.stderr.write(printable(line) + "\n")


def _finished(job: dict[str, Any]) -> str:
    """Summarize a succeeded import.

    Args:
        job: The decoded ``Job``.

    Returns:
        How many files were imported, and skipped if any.
    """
    skipped = sum(1 for p in job["problems"] if p["is_skip"])
    return f"imported {job['done']} files" + (f", skipped {skipped}" if skipped else "")


def parse_tag_rules(tag_rules: Sequence[str]) -> list[dict[str, str]]:
    """Turn ``PATTERN=TAG`` arguments into the API's tag rules; a malformed one is a usage error.

    Args:
        tag_rules: The ``PATTERN=TAG`` arguments.

    Returns:
        The rules, as ``{"pattern", "tag"}`` objects.

    Raises:
        UsageError: An argument has no pattern or no tag.
    """
    rules = []
    for rule in tag_rules:
        pattern, _, tag = rule.rpartition("=")
        if not pattern or not tag:
            message = (
                f"{printable(rule)!r} is not a tag rule; use PATTERN=TAG, e.g. 'docs/api/**=api'"
            )
            raise UsageError(message)
        rules.append({"pattern": pattern, "tag": tag})
    return rules


async def add_library(
    api: ApiClient,
    url: str,
    *,
    library_id: str | None = None,
    ref: str | None = None,
    include: Sequence[str] = (),
    exclude: Sequence[str] = (),
    tag_rules: Sequence[str] = (),
    credential: dict[str, str] | None = None,
    wait: bool = False,
    as_json: bool = False,
    interval: float = POLL_SECONDS,
    give_up_after: float = WAIT_SECONDS,
) -> None:
    """``POST /libraries``, then optionally follow the import job.

    Args:
        api: The API client.
        url: The repository's clone URL.
        library_id: The library's ``owner/repo`` ID; the server derives it from ``url`` if
            ``None``.
        ref: The version to import; the repository's default branch if ``None``.
        include: Path globs to import (everything when empty).
        exclude: Path globs to leave out.
        tag_rules: ``PATTERN=TAG`` arguments.
        credential: The repository credential, for a private repository.
        wait: Follow the import job until it ends.
        as_json: Print JSON for scripts instead of text.
        interval: Seconds between two polls of the job.
        give_up_after: Seconds to wait for the job at most.
    """
    rules = parse_tag_rules(tag_rules)
    body: dict[str, Any] = {
        "url": url,
        "library_id": library_id,
        "ref": ref,
        "include_paths": list(include),
        "exclude_paths": list(exclude),
        "tag_rules": rules,
        "credential": credential,
    }
    added = await api.request("POST", "/libraries", json={k: v for k, v in body.items() if v})
    await _report_added(
        api, added, wait=wait, as_json=as_json, interval=interval, give_up_after=give_up_after
    )


async def preview_import(
    api: ApiClient,
    url: str,
    *,
    ref: str | None = None,
    include: Sequence[str] = (),
    exclude: Sequence[str] = (),
    credential: dict[str, str] | None = None,
    as_json: bool = False,
) -> None:
    """``add --dry-run``: ``POST /repositories/preview`` with what ``add`` would send.

    Prints the files an import would take, how many there are and whether the list was cut;
    no sizes (the server would have to download every file to know them). Nothing is stored.

    Args:
        api: The API client.
        url: The repository's clone URL.
        ref: The version to look at; the repository's default branch if ``None``.
        include: Path globs to import (everything when empty).
        exclude: Path globs to leave out.
        credential: The repository credential, for a private repository.
        as_json: Print JSON for scripts instead of text.
    """
    body: dict[str, Any] = {
        "url": url,
        "ref": ref,
        "include_paths": list(include),
        "exclude_paths": list(exclude),
        "credential": credential,
    }
    preview = await api.request(
        "POST", "/repositories/preview", json={k: v for k, v in body.items() if v}
    )
    if as_json:
        dump(preview)
        return
    files, total = preview["files"], preview["total"]
    kind = preview["ref_kind"]
    sha = "" if kind == "commit" else f", {preview['commit_sha'][:9]}"  # the ref is the SHA
    where = f"{preview['ref']} ({kind}{sha})"
    if not total:
        say(f"Dry run of {where}: no file matches; check --path and --exclude. Nothing stored.")
        return
    noun = "file" if total == 1 else "files"
    say(f"Dry run of {where}: an import would take {total} {noun}. Nothing stored.")
    for path in files:
        say(path)
    if preview["truncated"]:
        say(f"... truncated: {len(files)} of {total} files listed.")


async def add_version(
    api: ApiClient,
    library: str,
    ref: str,
    *,
    credential: dict[str, str] | None = None,
    wait: bool = False,
    as_json: bool = False,
    interval: float = POLL_SECONDS,
    give_up_after: float = WAIT_SECONDS,
) -> None:
    """``POST /libraries/{owner}/{repo}/versions``, then optionally follow the import job.

    Args:
        api: The API client.
        library: ``owner/repo``.
        ref: The version to import.
        credential: The repository credential, when it changed.
        wait: Follow the import job until it ends.
        as_json: Print JSON for scripts instead of text.
        interval: Seconds between two polls of the job.
        give_up_after: Seconds to wait for the job at most.
    """
    body = {"ref": ref} | ({"credential": credential} if credential else {})
    added = await api.request("POST", f"{_library_path(library)}/versions", json=body)
    await _report_added(
        api, added, wait=wait, as_json=as_json, interval=interval, give_up_after=give_up_after
    )


async def _report_added(
    api: ApiClient,
    added: dict[str, Any],
    *,
    wait: bool,
    as_json: bool,
    interval: float,
    give_up_after: float,
) -> None:
    """Print what was added, after following its import job when asked to.

    Args:
        api: The API client.
        added: The decoded ``LibraryAdded``/``VersionAdded`` answer.
        wait: Follow the import job until it ends.
        as_json: Print JSON for scripts instead of text.
        interval: Seconds between two polls of the job.
        give_up_after: Seconds to wait for the job at most.
    """
    what = f"{added['library_id']}@{added['ref']}"
    job = None
    if wait:
        job = await wait_for_job(
            api,
            added["job_id"],
            label=what,
            progress=to_stderr,
            interval=interval,
            give_up_after=give_up_after,
        )
    if as_json:
        dump({"added": added, "job": job})
        return
    sha = added["commit_sha"][:9]
    say(f"Added {what} ({added['ref_kind']}, {sha}); import job {added['job_id']}.")
    if job:
        say(f"Done: {_finished(job)}.")
    else:
        say("The import runs in the background; follow it with --wait or in the web UI.")


async def _all_libraries(api: ApiClient) -> list[dict[str, Any]]:
    """``GET /libraries``, every page: the libraries the caller may see.

    Args:
        api: The API client.

    Returns:
        The libraries, as listed.
    """
    libraries: list[dict[str, Any]] = []
    cursor = None
    while True:
        params = {"limit": PAGE} | ({"cursor": cursor} if cursor else {})
        page = await api.request("GET", "/libraries", params=params)
        libraries += page["libraries"]
        if not (cursor := page["next_cursor"]):
            return libraries


async def list_libraries(api: ApiClient, *, as_json: bool = False) -> None:
    """``GET /libraries``, every page.

    Args:
        api: The API client.
        as_json: Print JSON for scripts instead of a table.
    """
    libraries = await _all_libraries(api)
    if as_json:
        dump({"libraries": libraries})
        return
    if not libraries:
        say("No libraries yet; add one with `exactdocs add <git-url>`.")
        return
    rows = [
        [
            lib["id"],
            ", ".join(
                r["ref"] + ("*" if r["is_default"] else "") for r in lib["refs"][:MAX_REFS_SHOWN]
            )
            + (f" (+{lib['version_count'] - MAX_REFS_SHOWN} more)"
               if lib["version_count"] > MAX_REFS_SHOWN else ""),
            lib["title"],
        ]
        for lib in libraries
    ]  # fmt: skip
    say_table(["LIBRARY", "VERSIONS (* default)", "TITLE"], rows)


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
    path = f"{_library_path(library)}/versions/reimport"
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
        return await api.request("POST", f"{_library_path(library)}/sync")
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
            say(f"{ref}: {_finished(job)}.")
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


def removal_prompt(target: str) -> str:
    """Return the question asked before a removal.

    Args:
        target: ``/owner/repo`` or ``/owner/repo/ref``.

    Returns:
        The question, naming what would be removed.
    """
    library, ref = split_target(target)
    what = f"version {ref} of /{library}" if ref else f"/{library} with all its versions"
    return f"Remove {what}? Its imported content is deleted. [y/N] "


async def remove(api: ApiClient, target: str, *, as_json: bool = False) -> None:
    """``DELETE`` a version (``/owner/repo/ref``) or a whole library (``/owner/repo``).

    Args:
        api: The API client.
        target: ``/owner/repo`` or ``/owner/repo/ref``.
        as_json: Print JSON for scripts instead of text.
    """
    library, ref = split_target(target)
    path = _library_path(library) + (f"/versions/{quote(ref, safe='/')}" if ref else "")
    result = await api.request("DELETE", path)
    if as_json:
        dump(result)
        return
    what = f"{result['ref']} of {result['library']}" if result["ref"] else result["library"]
    say(f"Removed {what}.")
    if result["ref"] and result["default_version"]:
        say(f"{result['library']} now resolves to {result['default_version']}.")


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


async def create_token(
    api: ApiClient, name: str, days: int | None, *, library_ids: list[str] | None = None
) -> dict[str, Any]:
    """``POST /tokens`` (a session is needed) and return the grant; ``days=None`` never expires.

    Args:
        api: The API client, signed in with a session.
        name: The token's name.
        days: Days until the token expires, or ``None`` for never.
        library_ids: Selected libraries; ``None`` leaves user access unrestricted.

    Returns:
        The decoded ``TokenGrant``, with the secret.
    """
    body: dict[str, Any] = {"name": name}
    if library_ids is not None:
        body["library_ids"] = library_ids
    if days is not None:
        body["expires_at"] = (datetime.now(UTC) + timedelta(days=days)).isoformat()
    return await api.request("POST", "/tokens", json=body)


async def token_create(
    api: ApiClient,
    name: str,
    days: int | None,
    *,
    as_json: bool,
    library_ids: list[str] | None = None,
) -> None:
    """Create a token; the secret is shown this once.

    Args:
        api: The API client, signed in with a session.
        name: The token's name.
        days: Days until the token expires, or ``None`` for never.
        library_ids: Selected libraries; ``None`` leaves user access unrestricted.
        as_json: Print JSON for scripts instead of text.
    """
    grant = await create_token(api, name, days, library_ids=library_ids)
    if as_json:
        dump(grant)
        return
    say(f"Created token {grant['name']!r} ({grant['id']}); copy it now, it is not shown again:")
    sys.stdout.write(printable(grant["token"]) + "\n")


async def token_list(api: ApiClient, *, as_json: bool) -> None:
    """``GET /tokens``.

    Args:
        api: The API client, signed in with a session.
        as_json: Print JSON for scripts instead of a table.
    """
    tokens = (await api.request("GET", "/tokens"))["tokens"]
    if as_json:
        dump({"tokens": tokens})
        return
    rows = [
        [t["id"], t["name"], t["prefix"] + "...", (t["expires_at"] or "never")[:10],
         (t["last_used_at"] or "never")[:10]]
        for t in tokens
    ]  # fmt: skip
    say_table(["ID", "NAME", "PREFIX", "EXPIRES", "LAST USED"], rows)


async def token_revoke(api: ApiClient, token_id: str) -> None:
    """``DELETE /tokens/{id}``.

    Args:
        api: The API client, signed in with a session.
        token_id: The token's ID.
    """
    await api.request("DELETE", f"/tokens/{quote(token_id, safe='')}")
    say(f"Revoked token {token_id}.")


def _one_line(text: str) -> str:
    """Join a text's lines and collapse its whitespace.

    Args:
        text: The text.

    Returns:
        The text on one line.
    """
    return " ".join(text.split())


async def find_library(
    api: ApiClient, name: str, query: str | None, *, as_json: bool = False
) -> None:
    """``ctx7 library``: ``GET /c7/search``; a missing query defaults to the name.

    Args:
        api: The API client.
        name: The library name to look for.
        query: What the user wants to do with it, to rank the matches.
        as_json: Print the bare result list as JSON instead of text.
    """
    found = await api.request(
        "GET", "/c7/search", params={"libraryName": name, "query": query or name}
    )
    results = found["results"]
    if as_json:  # ctx7 prints the bare list; the notice goes to stderr to keep stdout parseable
        to_stderr(found["notice"])
        dump(results)
        return
    say(found["notice"])
    if not results:
        say(f"No libraries found matching {name!r}")
        return
    for number, entry in enumerate(results, 1):
        say("")
        say(f"{number}. Title: {_one_line(entry['title'])}")
        say(f"   Context7-compatible library ID: {_one_line(entry['id'])}")
        say(f"   Description: {_one_line(entry['description'])}")
        say(f"   Default version: {_one_line(entry['defaultVersion'])}")
        say(f"   Articles: {entry['articles']}")
        say(f"   Chunks: {entry['totalSnippets']}")
        say(f"   Versions: {', '.join(_one_line(v) for v in entry['versions'])}")
        say(f"   Source: {_one_line(entry['sourceUrl'])}")


async def query_docs(
    api: ApiClient, library_id: str, query: str, *, language: str | None = None, as_json: bool
) -> None:
    """``ctx7 docs``: ``GET /c7/docs``. The text keeps the server's notice and line breaks.

    Args:
        api: The API client.
        library_id: ``/owner/repo``, ``/owner/repo/version`` or ``/owner/repo@version``.
        query: What to look for.
        language: Put chunks with code in this language first (it does not filter).
        as_json: Print the JSON answer instead of the text.

    Raises:
        UsageError: The library ID is not one of the accepted forms.
    """
    if not LIBRARY_ID.match(library_id):
        message = (
            f"invalid library ID {printable(library_id)!r}; expected /owner/repo, "
            "/owner/repo/version or /owner/repo@version (find it with `exactdocs library <name>`)"
        )
        raise UsageError(message)
    params = {"libraryId": library_id, "query": query, "type": "json" if as_json else "txt"}
    if language:
        params["language"] = language
    if as_json:
        dump(await api.request("GET", "/c7/docs", params=params))
        return
    text = printable_text(await api.request_text("GET", "/c7/docs", params=params))
    sys.stdout.write(text if text.endswith("\n") else text + "\n")


# --- the sources file (exactdocs.sources.yaml) ----------------------------------------------


class SourcesFailedError(ClientError):
    """Apply ran, but at least one library has an error; the others were applied."""


class _AnchorRefusedError(yaml.YAMLError):
    """The sources file uses a YAML anchor or alias."""

    def __init__(self, mark: yaml.Mark | None) -> None:
        """Keep where the anchor or alias is.

        Args:
            mark: Its position in the file, if known.
        """
        super().__init__("anchor or alias")
        self.problem_mark = mark


class _NoAliasLoader(yaml.SafeLoader):
    """``SafeLoader`` that refuses anchors and aliases while composing.

    Aliases are expanded on load, so a few hundred bytes of nested ``&a``/``*a`` can grow
    into gigabytes; the size cap does not bound that. A sources file has no use for them.
    """

    def compose_node(self, parent: yaml.Node | None, index: object) -> yaml.Node | None:
        """Compose the next node, unless it is an alias or carries an anchor.

        Args:
            parent: The node it belongs to.
            index: Its key or position in ``parent``.

        Returns:
            The node, as ``SafeLoader`` composes it.

        Raises:
            _AnchorRefusedError: The node is an alias or carries an anchor.
        """
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None) is not None:
            raise _AnchorRefusedError(event.start_mark)
        return super().compose_node(parent, index)


def _load_yaml(text: str) -> object:
    """Load one YAML document with ``_NoAliasLoader``.

    Args:
        text: The document.

    Returns:
        Its content.
    """
    loader = _NoAliasLoader(text)
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


def read_sources(path: str) -> dict[str, Any]:
    """Load a sources file as YAML (safe, no anchors or aliases), capped; the server gets JSON.

    Args:
        path: The file.

    Returns:
        The file's content, JSON-safe (a YAML date becomes its text and the server refuses it).

    Raises:
        UsageError: It cannot be read, is too large, is not YAML, uses an anchor or alias,
            or is not a mapping.
    """
    try:
        data = _read_capped(path, MAX_SOURCES_BYTES, secret=False)
        text = data.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        message = f"cannot read {printable(path)} ({exc.__class__.__name__})"
        raise UsageError(message) from None
    if len(data) > MAX_SOURCES_BYTES:
        message = f"{printable(path)} is over {MAX_SOURCES_BYTES // 1024} KB"
        raise UsageError(message)
    try:
        loaded = _load_yaml(text)
    except _AnchorRefusedError as exc:
        where = exc.problem_mark
        line = f" at line {where.line + 1}" if where is not None else ""
        message = (
            f"{printable(path)} uses a YAML anchor or alias{line}; "
            "a sources file cannot use them, write each value out"
        )
        raise UsageError(message) from None
    except yaml.YAMLError as exc:
        where = getattr(exc, "problem_mark", None)
        line = f" at line {where.line + 1}" if where is not None else ""
        message = f"{printable(path)} is not valid YAML{line}"
        raise UsageError(message) from None
    if not isinstance(loaded, dict):
        message = f"{printable(path)} is not a sources file: expected `version` and `libraries`"
        raise UsageError(message)
    return json.loads(json.dumps(loaded, default=str))


def _paths_change(name: str, change: dict[str, Any] | None) -> list[str]:
    """Describe one changed setting in a line, if it changes.

    Args:
        name: The setting.
        change: Its ``before`` and ``after``, or None.

    Returns:
        The line, or nothing.
    """
    if change is None:
        return []
    return [f"      {name}: {json.dumps(change['before'])} -> {json.dumps(change['after'])}"]


def _schedule_text(schedule: dict[str, Any] | None) -> str:
    """Describe a scheduled check briefly.

    Args:
        schedule: Its settings; None: off.

    Returns:
        The description.
    """
    if schedule is None:
        return "off"
    tags = schedule["tag_pattern"] or "no tags"
    branches = ", branches" if schedule["sync_branches"] else ""
    return f"{tags} keep {schedule['keep_last']} every {schedule['interval_minutes']} min{branches}"


def _update_lines(update: dict[str, Any]) -> list[str]:
    """Describe what apply changes in one library.

    Args:
        update: One ``update`` entry of the plan.

    Returns:
        The lines under the library's line.
    """
    lines = [
        *_paths_change("include_paths", update["include_paths"]),
        *_paths_change("exclude_paths", update["exclude_paths"]),
        *_paths_change("tag_rules", update["tag_rules"]),
        *_paths_change("chunking", update["chunking"]),
        *_paths_change("title", update["title"]),
        *_paths_change("description", update["description"]),
    ]
    if update["refs_to_add"]:
        lines.append(f"      refs to add: {', '.join(update['refs_to_add'])}")
    if (schedule := update["auto_sync"]) is not None:
        before, after = _schedule_text(schedule["before"]), _schedule_text(schedule["after"])
        lines.append(f"      auto_sync: {before} -> {after}")
    if update["job_kind"]:
        lines.append(f"      queues: {update['job_kind']}")
    if update["undeclared_versions"]:
        fate = "removed" if update["remove_undeclared_versions"] else "kept; --prune removes them"
        lines.append(
            f"      undeclared versions ({fate}): {', '.join(update['undeclared_versions'])}"
        )
    return lines


def _plan_lines(plan: dict[str, Any]) -> list[str]:
    """Render a plan as a readable diff, one section per part.

    Args:
        plan: The plan as the server returned it.

    Returns:
        The lines.
    """
    lines: list[str] = []
    if plan["create"]:
        lines.append("create:")
        lines += [f"  + {c['id']}  ({', '.join(c['refs'])})" for c in plan["create"]]
    if plan["update"]:
        lines.append("update:")
        for update in plan["update"]:
            lines += [f"  ~ {update['library_id']}", *_update_lines(update)]
    if plan["unchanged"]:
        lines.append("unchanged:")
        lines += [f"  = {library}" for library in plan["unchanged"]]
    if plan["undeclared"]:
        lines.append("undeclared:")
        lines += [
            f"  - {u['library_id']}  (will be removed)"
            if u["will_be_removed"]
            else f"  ? {u['library_id']}  (kept; --prune removes it)"
            for u in plan["undeclared"]
        ]
    if plan["errors"]:
        lines.append("errors:")
        lines += [f"  ! {e['library_id']}: {e['detail']} [{e['error']}]" for e in plan["errors"]]
    if not plan["changes"]:
        lines.append("No changes.")
    return lines


def _sources_timeout(sources: dict[str, Any]) -> float:
    """Seconds to wait for the server to plan or apply a sources file.

    The server works through the file library by library and answers once, so one request's
    timeout is too short for a file of any size (#422).

    Args:
        sources: The file's content.

    Returns:
        ``TIMEOUT_SECONDS`` plus ``SOURCES_SECONDS_PER_LIBRARY`` per declared library.
    """
    libraries = sources.get("libraries")
    count = len(libraries) if isinstance(libraries, list) else 0
    return TIMEOUT_SECONDS + SOURCES_SECONDS_PER_LIBRARY * count


async def plan_sources(api: ApiClient, path: str, *, prune: bool, as_json: bool) -> None:
    """``POST /sources/plan`` with the file and print the diff; nothing changes on the server.

    Args:
        api: The API client.
        path: The sources file.
        prune: Show undeclared libraries and versions as removed.
        as_json: Print JSON for scripts instead of text.
    """
    sources = read_sources(path)
    body = {"sources": sources, "prune": prune}
    plan = await api.request(
        "POST", "/sources/plan", json=body, read_timeout=_sources_timeout(sources)
    )
    if as_json:
        dump(plan)
        return
    for line in _plan_lines(plan):
        say(line)


async def apply_sources(api: ApiClient, path: str, *, prune: bool, as_json: bool) -> None:
    """``POST /sources/apply`` with the file and print what was done, library by library.

    Args:
        api: The API client.
        path: The sources file.
        prune: Remove undeclared libraries and ``manual`` versions.
        as_json: Print JSON for scripts instead of text.

    Raises:
        SourcesFailedError: At least one library failed (after printing every outcome).
        ClientTimeoutError: The server did not answer within the file's budget; it may still
            be applying it.
    """
    sources = read_sources(path)
    body = {"sources": sources, "prune": prune}
    try:
        applied = await api.request(
            "POST", "/sources/apply", json=body, read_timeout=_sources_timeout(sources)
        )
    except ClientTimeoutError as exc:
        message = (
            f"{exc}; the server may still be applying the file: run `exactdocs sources plan` "
            "to see what is left (apply is safe to run again)"
        )
        raise ClientTimeoutError(message) from None
    if as_json:
        dump(applied)
    else:
        for line in _plan_lines(applied["plan"]):
            say(line)
        if applied["plan"]["changes"] or applied["failed"]:
            say("applied:")
            say_table(["LIBRARY", "ACTION", "JOBS"], [_outcome_row(r) for r in applied["results"]])
        for result in applied["results"]:
            if result["error"]:
                to_stderr(f"{result['library_id']}: {result['error']} [{result['error_code']}]")
    if applied["failed"]:
        message = f"{applied['failed']} of the libraries failed; the others were applied"
        raise SourcesFailedError(message)


def _outcome_row(result: dict[str, Any]) -> list[str]:
    """One row of the apply table.

    Args:
        result: One library's outcome.

    Returns:
        Its cells.
    """
    return [result["library_id"], result["action"], ", ".join(result["jobs"]) or "-"]


# --- sources export ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ExportedLibrary:
    """One library as ``sources export`` writes it: its entry, or why it has none."""

    library: str
    """The library ID, as the instance spells it."""
    entry: dict[str, Any] | None
    """Its sources entry in the file's key order; ``None``: it cannot be declared (``notes``)."""
    notes: tuple[str, ...] = ()
    """What the entry cannot say, each after the library ID in a comment line above it."""


def _ref_problem(url: str, ref: str) -> str | None:
    """Say why a sources file refuses the ref, if it does.

    Args:
        url: The library's repository URL.
        ref: The version's ref.

    Returns:
        The reason, as the file's model words it; ``None`` when the ref may be declared.
    """
    try:
        SourceLibrary(url=url, refs=[ref])
    except ValidationError as exc:
        reasons = [e["msg"] for e in exc.errors() if e["loc"][:1] == ("refs",)]
        return _reason(reasons[0]) if reasons else None
    return None


def _count(number: int, noun: str) -> str:
    """Count a noun in English.

    Args:
        number: How many.
        noun: The noun, singular.

    Returns:
        ``1 import``, ``2 imports``.
    """
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _reason(message: str) -> str:
    """Word a validation message for a comment: without pydantic's prefix, on one line.

    Args:
        message: The message.

    Returns:
        The reason.
    """
    return " ".join(message.removeprefix("Value error, ").split())


def _manual_refs(detail: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Pick the refs to declare: the ``manual`` versions, the default one first.

    ``auto`` versions belong to the scheduled check, which adds them again from its pattern. An
    entry holds at most ``MAX_SOURCE_REFS``: the default version and the newest imported ones
    are kept.

    Args:
        detail: ``GET /libraries/{owner}/{repo}``.

    Returns:
        The refs, and a note per manual version the file cannot declare.
    """
    manual = [v for v in detail["versions"] if v.get("origin", "manual") == "manual"]
    manual.sort(key=lambda v: not v["is_default"])  # stable: the rest keep the API's ref order
    refs: list[str] = []
    notes: list[str] = []
    for version in manual:
        if (problem := _ref_problem(detail["source_url"], version["ref"])) is None:
            refs.append(version["ref"])
        else:
            notes.append(f"has the version {json.dumps(version['ref'])} left out: {problem}")
    if len(refs) > MAX_SOURCE_REFS:
        imported = {v["ref"]: v.get("imported_at") or "" for v in manual}
        default = next((v["ref"] for v in manual if v["is_default"]), None)
        pinned = [default] if default in refs else []  # the default is an auto or refused ref
        newest = sorted((r for r in refs if r not in pinned), key=imported.__getitem__)[::-1]
        kept = {*pinned, *newest[: MAX_SOURCE_REFS - len(pinned)]}
        dropped = [r for r in refs if r not in kept]
        refs = [r for r in refs if r in kept]
        notes.append(
            f"has {_count(len(dropped), 'older manual version')} left out, as an entry holds "
            f"at most {MAX_SOURCE_REFS} refs: {', '.join(map(json.dumps, dropped))}"
        )
    return refs, notes


def _no_refs_note(detail: dict[str, Any], *, refused: bool) -> str:
    """Say why a library has no ref to declare.

    Args:
        detail: ``GET /libraries/{owner}/{repo}``.
        refused: Whether it has manual versions, none of which a sources file accepts.

    Returns:
        The note.
    """
    if refused:
        return "is not exported: a sources file refuses every one of its manual versions"
    if detail["versions"]:
        return (
            "is not exported: it has only auto versions, which its scheduled check imports, and "
            "an entry needs at least one manual ref"
        )
    return (
        "is not exported: it has no version yet (its first import is queued, running or failed), "
        "and an entry needs at least one ref; export again once it is imported"
    )


def _chunking(chunking: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Declare the stored chunking, unless it predates the bound a sources file checks.

    Args:
        chunking: The library's ``settings.chunking``.

    Returns:
        The chunking to declare (``None``: left out), and why it is left out.
    """
    sizes = (chunking["min_chars"], chunking["max_chars"] or 0)
    if max(sizes) > DEFAULT_MAX_SECTION_CHARS:
        note = (
            f"has its chunking left out: a size above {DEFAULT_MAX_SECTION_CHARS} characters, "
            "stored before that bound, which a sources file refuses; the library keeps it"
        )
        return None, [note]
    return {k: chunking[k] for k in ("split_level", "min_chars", "max_chars", "chunker")}, []


def _checked(entry: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """Drop the settings a sources file refuses, so the entry is valid; note each one.

    Args:
        entry: The entry as read from the instance.

    Returns:
        The valid entry (``None`` when its URL, ID or refs are refused) and the notes.
    """
    notes: list[str] = []
    while True:
        try:
            SourceLibrary.model_validate(entry)
        except ValidationError as exc:
            problems: dict[str, str] = {}
            for error in exc.errors():
                problems.setdefault(str(error["loc"][0]) if error["loc"] else "", error["msg"])
            if refused := sorted(problems.keys() & {"url", "id", "refs", ""}):
                why = "; ".join(f"{name or 'entry'}: {_reason(problems[name])}" for name in refused)
                return None, [*notes, f"is not exported: a sources file refuses its {why}"]
            for name in sorted(problems):
                entry = {k: v for k, v in entry.items() if k != name}
                notes.append(f"has its {name} left out: {_reason(problems[name])}")
        else:
            return entry, notes


def _derived_id(url: str) -> str | None:
    """Return the library ID the URL gives, as when a library is added.

    Args:
        url: The repository URL.

    Returns:
        The lower-case ID, or ``None`` when the URL gives none.
    """
    try:
        return RepositoryUrl.parse(url).library_id.lower()
    except InvalidRepositoryUrlError:
        return None


def source_entry(
    detail: dict[str, Any], schedule: dict[str, Any], *, private: bool
) -> ExportedLibrary:
    """Write one library as a sources entry that plans no change against the same instance.

    Every setting a sources file manages is declared: the paths, tag rules and chunking as
    stored, the scheduled check (``false`` when off), and the title and description only when
    an owner typed them (a README's text keeps following the README). The ``id`` is declared
    only when the URL does not give it.

    Args:
        detail: ``GET /libraries/{owner}/{repo}``.
        schedule: ``GET /libraries/{owner}/{repo}/auto-sync``.
        private: Whether a credential is stored for the library (``.../access``).

    Returns:
        The entry, or ``None`` with the reason when it cannot be declared.
    """
    library = detail["id"]
    notes = [PRIVATE_NOTE] if private else []
    refs, left_out = _manual_refs(detail)
    notes += left_out
    if not refs:
        notes.append(_no_refs_note(detail, refused=bool(left_out)))
        return ExportedLibrary(library=library, entry=None, notes=tuple(notes))
    if detail.get("default_pinned") and detail.get("default_version"):
        notes.append(
            f"has its default version pinned to {json.dumps(detail['default_version'])}, which a "
            "sources file does not manage: pin it again after `exactdocs sources apply`"
        )
    url = detail["source_url"]
    entry: dict[str, Any] = {"url": url}
    if _derived_id(url) != library.lower():
        entry["id"] = library
    settings = detail["settings"]
    entry |= {
        "refs": refs,
        "include_paths": list(settings["include_paths"]),
        "exclude_paths": list(settings["exclude_paths"]),
        "tag_rules": [{"pattern": r["pattern"], "tag": r["tag"]} for r in settings["tag_rules"]],
    }
    chunking, left_out = _chunking(settings["chunking"])
    notes += left_out
    if chunking is not None:
        entry["chunking"] = chunking
    if detail.get("title_edited"):
        entry["title"] = detail["title"]
    if detail.get("description_edited"):
        entry["description"] = detail["description"]
    entry["auto_sync"] = (
        {k: schedule[k] for k in ("tag_pattern", "keep_last", "interval_minutes", "sync_branches")}
        if schedule["enabled"]
        else False
    )
    checked, left_out = _checked(entry)
    return ExportedLibrary(library=library, entry=checked, notes=(*notes, *left_out))


class _ExportDumper(yaml.SafeDumper):
    """``SafeDumper`` that also quotes text a YAML 1.2 reader would take for a number or null."""


def _represent_text(dumper: yaml.SafeDumper, text: str) -> yaml.ScalarNode:
    """Represent a string; quoted when YAML 1.2 would read it plain as something else.

    PyYAML follows YAML 1.1, so it writes ``1e3`` or ``0o17`` plain; an editor that checks the
    file with the JSON Schema reads them as numbers. ``read_sources`` reads them as text either way.

    Args:
        dumper: The dumper.
        text: The string.

    Returns:
        The node.
    """
    if YAML_12_PLAIN_SCALAR.fullmatch(text):
        return dumper.represent_scalar("tag:yaml.org,2002:str", text, style="'")
    return dumper.represent_str(text)


_ExportDumper.add_representer(str, _represent_text)


def _comments(exported: ExportedLibrary) -> str:
    """Render a library's notes as comment lines, indented like a list item.

    Args:
        exported: The library.

    Returns:
        The lines; empty when there is no note.
    """
    return "".join(f"  # {printable(exported.library)} {note}\n" for note in exported.notes)


def sources_document(exported: Sequence[ExportedLibrary]) -> str:
    """Render a sources file: the libraries by ID, each with its notes as comments above it.

    Args:
        exported: The libraries.

    Returns:
        The YAML text, which ``read_sources`` and the JSON Schema accept.
    """
    ordered = sorted(exported, key=lambda e: (e.library.lower(), e.library))
    if not any(e.entry is not None for e in ordered):
        return (
            SOURCES_EXPORT_HEADER + "version: 1\nlibraries: []\n" + "".join(map(_comments, ordered))
        )
    parts = [SOURCES_EXPORT_HEADER, "version: 1\nlibraries:\n"]
    for item in ordered:
        parts.append(_comments(item))
        if item.entry is not None:
            text = yaml.dump(
                [item.entry],
                Dumper=_ExportDumper,
                sort_keys=False,
                allow_unicode=True,
                width=1_000_000,
            )
            lines = text.splitlines(keepends=True)  # a blank line inside a text stays blank
            parts.append("".join(f"  {line}" if line.strip() else line for line in lines))
    return "".join(parts)


async def _exported(api: ApiClient, library: str) -> ExportedLibrary | None:
    """Read one library's settings, versions, scheduled check and access, and write its entry.

    Args:
        api: The API client.
        library: The library ID.

    Returns:
        The library, or ``None`` when it was removed meanwhile.

    Raises:
        ApiError: The server refused a read other than with 404.
    """
    path = _library_path(library)
    try:
        detail = await api.request("GET", path)
        schedule = await api.request("GET", f"{path}/auto-sync")
        access = await api.request("GET", f"{path}/access")
        unfinished = await api.request("GET", f"{path}/jobs", params=UNFINISHED_IMPORTS)
    except ApiError as exc:
        if exc.status == HTTPStatus.NOT_FOUND:  # removed since it was listed
            return None
        raise
    exported = source_entry(detail, schedule, private=access["private"])
    note = unfinished_note(exported, unfinished)
    return exported if note is None else replace(exported, notes=(*exported.notes, note))


def unfinished_note(exported: ExportedLibrary, unfinished: dict[str, Any]) -> str | None:
    """Note the imports still queued or running whose version the file may lack.

    An import of a ref the entry already declares (a branch being synced) is no reason.

    Args:
        exported: The library as exported.
        unfinished: ``GET .../jobs`` with ``UNFINISHED_IMPORTS``: a page and the total.

    Returns:
        The note, or ``None`` when every such import refreshes a declared ref.
    """
    declared = set(exported.entry["refs"]) if exported.entry is not None else set()
    jobs = unfinished["jobs"]
    missing = sorted({v for job in jobs if (v := job.get("version")) and v not in declared})
    if not missing and unfinished["total"] <= len(jobs):
        return None
    adding = f", adding {', '.join(map(json.dumps, missing))}" if missing else ""
    return (
        f"has {_count(unfinished['total'], 'import')} queued or running{adding}: the versions "
        "they add may not be in this file; export again once they finish"
    )


def _refuse_existing(output: str | None, *, force: bool) -> None:
    """Refuse to replace a file before anything is read from the server.

    Args:
        output: The file to write; ``None``: stdout.
        force: Replace it when it exists.

    Raises:
        UsageError: It exists and ``force`` is not set.
    """
    if output is not None and not force and os.path.lexists(output):
        message = f"{printable(output)} already exists; pass --force to replace it"
        raise UsageError(message)


def _write_file(output: str, text: str, *, force: bool) -> None:
    """Write the sources file; without ``force`` only when it does not exist yet.

    Args:
        output: The file.
        text: Its content.
        force: Replace it when it exists.

    Raises:
        UsageError: It exists (created meanwhile) without ``force``, or cannot be written.
    """
    try:
        with Path(output).open("w" if force else "x", encoding="utf-8") as file:
            file.write(text)
    except FileExistsError:
        message = f"{printable(output)} already exists; pass --force to replace it"
        raise UsageError(message) from None
    except OSError as exc:
        message = f"cannot write {printable(output)} ({exc.__class__.__name__})"
        raise UsageError(message) from None


def _write_stdout(text: str) -> None:
    """Write the file to stdout as UTF-8, whatever the terminal's encoding.

    Args:
        text: The file.
    """
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:  # a text-only stream (tests, redirect_stdout to StringIO)
        sys.stdout.write(text)
        return
    sys.stdout.flush()
    buffer.write(text.encode("utf-8"))
    buffer.flush()


async def export_sources(api: ApiClient, *, output: str | None, force: bool) -> None:
    """Write the libraries the caller may see as a sources file, to stdout or ``output``.

    Each library's notes (private, left out) are comments in the file and go to stderr too.

    Args:
        api: The API client.
        output: The file to write; ``None``: stdout.
        force: Replace ``output`` when it exists.

    Raises:
        UsageError: More libraries than a sources file may declare (nothing is written).
    """
    _refuse_existing(output, force=force)
    exported = [
        found
        for listed in await _all_libraries(api)
        if (found := await _exported(api, listed["id"])) is not None
    ]
    declared = sum(e.entry is not None for e in exported)
    if declared > MAX_SOURCES:
        message = (
            f"{declared} libraries to export, but a sources file declares at most {MAX_SOURCES}; "
            "nothing was written (an API token limited to some libraries exports only those)"
        )
        raise UsageError(message)
    text = sources_document(exported)
    for item in sorted(exported, key=lambda e: (e.library.lower(), e.library)):
        for note in item.notes:
            to_stderr(f"{item.library} {note}")
    if output is None:
        _write_stdout(text)
        return
    _write_file(output, text, force=force)
    say(f"Wrote {declared} of {len(exported)} libraries to {output}.")
