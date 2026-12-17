"""Versions commands."""

import sys
from typing import Annotated

from cyclopts import App, Parameter

from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ClientError,
)
from exactdocs.bootstrap.cli.commands.registry import app
from exactdocs.bootstrap.cli.commands.remote.login import read_credential, session
from exactdocs.bootstrap.cli.commands.remote.options import (
    CredentialTokenOption,
    JsonOption,
    PasswordStdin,
    TokenOption,
    UrlOption,
    UsernameOption,
    WaitOption,
    WaitTimeout,
    api_client,
    call_remote,
)
from exactdocs.bootstrap.cli.constants import (
    EXIT_FAILED,
    EXIT_USAGE,
)
from exactdocs.bootstrap.cli.library import exit_code

version = App(name="version", help="Versions of a library.")
app.command(version)


@version.command(name="add")
def version_add(
    library: str,
    ref: str,
    *,
    git_token_file: Annotated[
        str | None, Parameter(help="Replace the stored access token (file).")
    ] = None,
    git_user: Annotated[str | None, Parameter(help="User name that goes with the token.")] = None,
    ssh_key: Annotated[str | None, Parameter(help="Replace the stored deploy key (file).")] = None,
    username: UsernameOption = None,
    password_stdin: PasswordStdin = False,
    wait: WaitOption = False,
    wait_timeout: WaitTimeout = 600,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: CredentialTokenOption = None,
) -> None:
    """Import another version (tag, branch or commit) of a library, with its settings.

    Args:
        library: The library, /owner/repo.
        ref: Tag, branch or commit to import.
        git_token_file: Replace the stored access token (file).
        git_user: User name that goes with the token.
        ssh_key: Replace the stored deploy key (file).
        username: Who signs in; asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
        wait: Wait for the import and show its progress (on stderr).
        wait_timeout: With --wait: seconds to follow the import before leaving it to the server.
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); ignored with a git
            credential, which needs your password instead.
    """
    credential = read_credential(git_token_file, ssh_key, git_user)

    async def go(api: ApiClient) -> None:
        """Add the version.

        Args:
            api: The API client.
        """
        await lib.add_version(
            api,
            library,
            ref,
            credential=credential,
            wait=wait,
            as_json=json_output,
            give_up_after=wait_timeout,
        )

    async def work() -> None:
        """Run it with the token, or with a session when a credential is sent."""
        if credential is None:
            async with api_client(url, token) as api:
                await go(api)
        else:
            async with session(url, username, password_stdin=password_stdin) as api:
                await go(api)

    call_remote(work())


@app.command
def sync(
    library: str,
    *,
    confirm: Annotated[
        bool,
        Parameter(
            help="Confirm every tag of the library that moved upstream: re-import each at the "
            "commit it names now (old and new commit are printed)."
        ),
    ] = False,
    confirm_tag: Annotated[
        list[str] | None,
        Parameter(help="Confirm only this moved tag; repeatable. Other moved tags stay reported."),
    ] = None,
    wait: WaitOption = False,
    wait_timeout: WaitTimeout = 600,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Re-sync the branch versions of a library; moved tags are re-imported only on --confirm.

    Args:
        library: The library, /owner/repo.
        confirm: Confirm every tag of the library that moved upstream.
        confirm_tag: Confirm only this moved tag; repeatable.
        wait: Wait for the import and show its progress (on stderr).
        wait_timeout: With --wait: seconds to follow the import before leaving it to the server.
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.

    Raises:
        SystemExit: Both --confirm and --confirm-tag are given.
    """
    if confirm and confirm_tag:  # "every moved tag" and "only these" cannot both be meant
        sys.stderr.write("exactdocs: use --confirm or --confirm-tag, not both\n")
        raise SystemExit(EXIT_USAGE)

    async def work() -> None:
        """Sync the library."""
        async with api_client(url, token) as api:
            await lib.sync_library(
                api,
                library,
                confirm=confirm or confirm_tag or False,
                wait=wait,
                as_json=json_output,
                give_up_after=wait_timeout,
            )

    call_remote(work())


@app.command
def remove(
    target: str,
    *,
    yes: Annotated[bool, Parameter(name=["--yes", "-y"], help="Do not ask first.")] = False,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Remove a version (/owner/repo/ref) or a whole library (/owner/repo) and its content.

    Args:
        target: /owner/repo/ref or /owner/repo.
        yes: Do not ask first.
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.

    Raises:
        SystemExit: There is no terminal to confirm on, the target is malformed, or the removal
            was not confirmed.
    """
    if not yes:
        if not sys.stdin.isatty():
            sys.stderr.write("exactdocs: no terminal to confirm the removal; pass --yes\n")
            raise SystemExit(EXIT_USAGE)
        try:
            lib.split_target(target)  # a bad target is a usage error before any question
            sys.stderr.write(lib.removal_prompt(target))  # stderr: stdout may be --json
            sys.stderr.flush()
            answer = sys.stdin.readline()
        except ClientError as exc:
            sys.stderr.write(f"exactdocs: {exc}\n")
            raise SystemExit(exit_code(exc)) from None
        except KeyboardInterrupt:
            answer = ""
        if answer.strip().lower() not in {"y", "yes"}:
            sys.stderr.write("exactdocs: not removed\n")
            raise SystemExit(EXIT_FAILED)

    async def work() -> None:
        """Remove the target."""
        async with api_client(url, token) as api:
            await lib.remove(api, target, as_json=json_output)

    call_remote(work())


jobs = App(name="jobs", help="Background jobs: imports, syncs, re-processing, embedding.")
app.command(jobs)


@jobs.command(name="cancel")
def jobs_cancel(
    job_id: str,
    *,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Cancel a queued or running job (needs the contributor role on its library).

    A queued job never starts; a running one stops after the step it is running (an embedding
    after the batch in flight), keeping what it finished.

    Args:
        job_id: The job's ID (the web UI and `--json` output show it).
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
    """

    async def work() -> None:
        """Cancel the job."""
        async with api_client(url, token) as api:
            await lib.cancel_job(api, job_id, as_json=json_output)

    call_remote(work())
