"""Sources commands."""

from typing import Annotated

from cyclopts import App, Parameter

from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.commands.registry import app
from exactdocs.bootstrap.cli.commands.remote.options import (
    JsonOption,
    TokenOption,
    UrlOption,
    api_client,
    call_remote,
)

sources = App(
    name="sources",
    help="Declare libraries in exactdocs.sources.yaml, review the diff, apply it.",
)
app.command(sources)

type PruneOption = Annotated[
    bool,
    Parameter(help="Also remove the libraries and manual versions the file does not declare."),
]


@sources.command(name="plan")
def sources_plan(
    file: Annotated[str, Parameter(help="The sources file, e.g. exactdocs.sources.yaml.")],
    *,
    prune: PruneOption = False,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Show what applying the sources file would change; the server changes nothing.

    Args:
        file: The sources file, e.g. exactdocs.sources.yaml.
        prune: Show the undeclared libraries and manual versions as removed.
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
    """

    async def work() -> None:
        """Plan the file."""
        async with api_client(url, token) as api:
            await lib.plan_sources(api, file, prune=prune, as_json=json_output)

    call_remote(work())


@sources.command(name="apply")
def sources_apply(
    file: Annotated[str, Parameter(help="The sources file, e.g. exactdocs.sources.yaml.")],
    *,
    prune: PruneOption = False,
    json_output: JsonOption = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Apply the sources file: create, update and, with --prune, remove libraries.

    Args:
        file: The sources file, e.g. exactdocs.sources.yaml.
        prune: Also remove the libraries and manual versions the file does not declare.
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
    """

    async def work() -> None:
        """Apply the file."""
        async with api_client(url, token) as api:
            await lib.apply_sources(api, file, prune=prune, as_json=json_output)

    call_remote(work())


@sources.command(name="export")
def sources_export(
    *,
    output: Annotated[
        str | None,
        Parameter(name=["--output", "-o"], help="Write the file here instead of to stdout."),
    ] = None,
    force: Annotated[bool, Parameter(help="Replace the --output file if it exists.")] = False,
    url: UrlOption = None,
    token: TokenOption = None,
) -> None:
    """Write the instance's libraries as a sources file that plans no change against it.

    Every library you can see, by ID, with every setting a sources file manages and its manual
    versions as refs. It holds no credential: a private library gets a comment instead.

    Args:
        output: Write the file here instead of to stdout.
        force: Replace the --output file if it exists.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
    """

    async def work() -> None:
        """Export the libraries."""
        async with api_client(url, token) as api:
            await lib.export_sources(api, output=output, force=force)

    call_remote(work())
