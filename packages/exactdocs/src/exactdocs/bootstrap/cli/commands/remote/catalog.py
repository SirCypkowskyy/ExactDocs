"""Add libraries and search the catalog and its documentation."""

import sys
from typing import Annotated

from cyclopts import App, Parameter

from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ClientError,
)
from exactdocs.bootstrap.cli.commands.remote import client
from exactdocs.bootstrap.cli.commands.remote.auth import password_session
from exactdocs.bootstrap.cli.commands.remote.client import (
    CredentialTokenOption,
    JsonOption,
    PasswordStdin,
    TokenOption,
    UrlOption,
    UsernameOption,
    WaitOption,
    WaitTimeout,
    client_error,
)
from exactdocs.bootstrap.cli.constants import EXIT_USAGE


def add(
    git_url: str,
    *,
    id: Annotated[str | None, Parameter(name="--id", help="Library ID /owner/repo.")] = None,  # ruff: ignore[builtin-argument-shadowing]
    ref: Annotated[
        str | None, Parameter(help="Tag, branch or commit (default: default branch).")
    ] = None,
    path: Annotated[
        list[str] | None, Parameter(help="Folder, file or glob to import; repeatable.")
    ] = None,
    exclude: Annotated[list[str] | None, Parameter(help="Path to leave out; repeatable.")] = None,
    tag_rule: Annotated[list[str] | None, Parameter(help="PATTERN=TAG; repeatable.")] = None,
    git_token_file: Annotated[
        str | None, Parameter(help="File holding an access token for a private https repository.")
    ] = None,
    git_user: Annotated[str | None, Parameter(help="User name that goes with the token.")] = None,
    ssh_key: Annotated[
        str | None, Parameter(help="File holding an SSH deploy key (ssh URL).")
    ] = None,
    username: UsernameOption = None,
    password_stdin: PasswordStdin = False,
    wait: WaitOption = False,
    wait_timeout: WaitTimeout = 600,
    json_output: JsonOption = False,
    dry_run: Annotated[
        bool,
        Parameter(
            help="List the files the import would take (and how many) without adding anything; "
            "--id and --wait have no effect then, --tag-rule is only checked."
        ),
    ] = False,
    url: UrlOption = None,
    token: CredentialTokenOption = None,
) -> None:
    """Add a library from a git repository and queue its import.

    A private repository's credential is accepted from a signed-in session only, never from an
    API token: with --git-token-file or --ssh-key you are asked for your password.

    Args:
        git_url: The repository's clone URL.
        id: Library ID /owner/repo.
        ref: Tag, branch or commit (default: default branch).
        path: Folder, file or glob to import; repeatable.
        exclude: Path to leave out; repeatable.
        tag_rule: PATTERN=TAG; repeatable.
        git_token_file: File holding an access token for a private https repository.
        git_user: User name that goes with the token.
        ssh_key: File holding an SSH deploy key (ssh URL).
        username: Who signs in; asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
        wait: Wait for the import and show its progress (on stderr).
        wait_timeout: With --wait: seconds to follow the import before leaving it to the server.
        json_output: Print JSON for scripts.
        dry_run: List the files the import would take without adding anything.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); ignored with a git
            credential, which needs your password instead.

    Raises:
        SystemExit: A tag rule is malformed.
    """
    credential = client.credential(git_token_file, ssh_key, git_user)
    try:  # before any request or password prompt, so a dry run catches a bad rule too
        lib.parse_tag_rules(tag_rule or ())
    except ClientError as exc:
        raise SystemExit(client_error(exc)) from None

    async def go(api: ApiClient) -> None:
        """Preview the import, or add the library.

        Args:
            api: The API client.
        """
        if dry_run:
            await lib.preview_import(
                api,
                git_url,
                ref=ref,
                include=path or (),
                exclude=exclude or (),
                credential=credential,
                as_json=json_output,
            )
            return
        await lib.add_library(
            api,
            git_url,
            library_id=id,
            ref=ref,
            include=path or (),
            exclude=exclude or (),
            tag_rules=tag_rule or (),
            credential=credential,
            wait=wait,
            as_json=json_output,
            give_up_after=wait_timeout,
        )

    async def work() -> None:
        """Run it with the token, or with a session when a credential is sent."""
        if credential is None:
            async with client.api(url, token) as api:
                await go(api)
        else:
            async with password_session(url, username, password_stdin=password_stdin) as api:
                await go(api)

    client.call(work())


def libraries(
    *, json_output: JsonOption = False, url: UrlOption = None, token: TokenOption = None
) -> None:
    """List the libraries and their versions.

    Args:
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
    """

    async def work() -> None:
        """List the libraries."""
        async with client.api(url, token) as api:
            await lib.list_libraries(api, as_json=json_output)

    client.call(work())


def library(
    name: Annotated[str, Parameter(help="Library name to look for, e.g. react.")],
    /,
    *query: Annotated[
        str, Parameter(name="QUERY", help="What to look up; ranks the matches (default: the name).")
    ],
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Find the ID of a library by name (like `ctx7 library`); QUERY ranks the matches.

    Args:
        name: Library name to look for, e.g. react.
        *query: What to look up; ranks the matches (default: the name).
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
    """

    async def work() -> None:
        """Look the library up."""
        async with client.api(url, token) as api:
            await lib.find_library(api, name, " ".join(query) or None, as_json=json_output)

    client.call(work())


def docs(
    library_id: Annotated[
        str,
        Parameter(
            name="LIBRARY-ID",
            help="Library ID from 'exactdocs library', e.g. /owner/repo or /owner/repo@v1.",
        ),
    ],
    /,
    *query: Annotated[str, Parameter(name="QUERY", help="The question; several words are joined.")],
    language: Annotated[
        str | None,
        Parameter(help="Language you write in; chunks with code in it come first (no filter)."),
    ] = None,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Show what an agent gets for a question about a library (like `ctx7 docs`).

    Args:
        library_id: Library ID from 'exactdocs library', e.g. /owner/repo or /owner/repo@v1.
        *query: The question; several words are joined.
        language: Language you write in; chunks with code in it come first (no filter).
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.

    Raises:
        SystemExit: No question is given.
    """
    if not query:
        sys.stderr.write("exactdocs: docs needs a question after the library ID\n")
        raise SystemExit(EXIT_USAGE)

    async def work() -> None:
        """Ask the question."""
        async with client.api(url, token) as api:
            await lib.query_docs(
                api, library_id, " ".join(query), language=language, as_json=json_output
            )

    client.call(work())


catalog = App()
catalog.command(add)
catalog.command(libraries)
catalog.command(
    library,
    usage="Usage: exactdocs library [OPTIONS] NAME [QUERY...]",
)
catalog.command(
    docs,
    usage="Usage: exactdocs docs [OPTIONS] LIBRARY-ID QUERY...",
)
