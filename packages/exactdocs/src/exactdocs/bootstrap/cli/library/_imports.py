"""Preview and submit repository and version imports."""

from collections.abc import Sequence
from typing import Any

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    printable,
)
from exactdocs.bootstrap.cli.constants import (
    POLL_SECONDS,
    WAIT_SECONDS,
)
from exactdocs.bootstrap.cli.library._catalog import library_path
from exactdocs.bootstrap.cli.library._errors.usage import UsageError
from exactdocs.bootstrap.cli.library._jobs import finished, wait_for_job
from exactdocs.bootstrap.cli.library._output import dump, say, to_stderr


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
    added = await api.request("POST", f"{library_path(library)}/versions", json=body)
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
        say(f"Done: {finished(job)}.")
    else:
        say("The import runs in the background; follow it with --wait or in the web UI.")
