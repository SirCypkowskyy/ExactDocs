"""Preview and apply declared changes and report each library outcome."""

import json
from typing import Any

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ClientTimeoutError,
)
from exactdocs.bootstrap.cli.constants import (
    SOURCES_SECONDS_PER_LIBRARY,
    TIMEOUT_SECONDS,
)
from exactdocs.bootstrap.cli.library._errors.sources_failed import SourcesFailedError
from exactdocs.bootstrap.cli.library._output import dump, say, say_table, to_stderr
from exactdocs.bootstrap.cli.library._sources.read import read_sources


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
