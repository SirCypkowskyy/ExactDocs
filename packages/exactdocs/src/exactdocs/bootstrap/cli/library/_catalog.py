"""Resolve library IDs, browse the catalog and remove libraries or versions."""

import sys
from typing import Any
from urllib.parse import quote

from exactdocs.bootstrap.cli.client import (
    ApiClient,
    printable,
    printable_text,
)
from exactdocs.bootstrap.cli.constants import (
    LIBRARY_ID,
    MAX_REFS_SHOWN,
    PAGE,
)
from exactdocs.bootstrap.cli.library._errors.usage import UsageError
from exactdocs.bootstrap.cli.library._output import dump, say, say_table, to_stderr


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


def library_path(library: str) -> str:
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


async def all_libraries(api: ApiClient) -> list[dict[str, Any]]:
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
    libraries = await all_libraries(api)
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
    path = library_path(library) + (f"/versions/{quote(ref, safe='/')}" if ref else "")
    result = await api.request("DELETE", path)
    if as_json:
        dump(result)
        return
    what = f"{result['ref']} of {result['library']}" if result["ref"] else result["library"]
    say(f"Removed {what}.")
    if result["ref"] and result["default_version"]:
        say(f"{result['library']} now resolves to {result['default_version']}.")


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
