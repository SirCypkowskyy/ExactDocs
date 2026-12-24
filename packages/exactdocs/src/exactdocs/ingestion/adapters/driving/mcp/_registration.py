"""Register ``add_docs`` and ``import_status``."""

from collections.abc import Awaitable, Callable, Collection
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.server.auth import AuthCheck
from fastmcp.tools import ToolResult
from mcp.types import ToolAnnotations
from pydantic import Field

from exactdocs.ingestion.adapters.driving.mcp._adder import Adder
from exactdocs.ingestion.adapters.driving.mcp._answers import (
    no_articles_line,
    status_line,
    tool_answer,
)
from exactdocs.ingestion.adapters.driving.mcp._checks import ResolveHost
from exactdocs.ingestion.adapters.driving.mcp._known_library import KnownLibrary
from exactdocs.ingestion.constants._mcp import (
    MAX_MCP_PATH,
    MAX_MCP_PATHS,
    MAX_MCP_SOURCE,
    MAX_STATUS_JOBS,
    STATUS_SCAN,
)
from exactdocs.ingestion.dtos import GetJobQuery, JobSummary, ListJobsQuery
from exactdocs.ingestion.errors import NoArticlesError
from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    GetJob,
    ListJobs,
    ListLibraryJobs,
    SyncLibrary,
    UpdateLibrarySettings,
)
from exactdocs_kernel import MAX_NAME


def register_tools(
    mcp: FastMCP,
    *,
    add_library: AddLibrary,
    add_version: AddVersion,
    sync_library: SyncLibrary,
    update_library_settings: UpdateLibrarySettings,
    get_job: GetJob,
    list_jobs: ListJobs,
    list_library_jobs: ListLibraryJobs,
    find_library: Callable[[str], Awaitable[KnownLibrary | None]],
    resolve_library_name: Callable[[str], Awaitable[str]],
    hosts: Collection[str],
    resolve_host: ResolveHost,
    caller: Callable[[], str | None],
    auth: AuthCheck,
) -> None:
    """Register ``add_docs`` and ``import_status`` on ``mcp``, both behind ``auth``.

    Args:
        mcp: The server to register the tools on.
        add_library: Creates a library and queues its import.
        add_version: Queues the import of another version.
        sync_library: Re-syncs a library's branches.
        update_library_settings: Replaces the paths of a library with no imported version.
        get_job: Reads one job.
        list_jobs: Lists the newest jobs the caller may read.
        list_library_jobs: Lists a library's jobs, for the import already in progress.
        find_library: The library of an ID, ``None`` when there is none the caller may read.
        resolve_library_name: The ID of the one library a name means.
        hosts: The lower-case hosts imports over MCP may use.
        resolve_host: Resolves a host name, for the address check.
        caller: The account ID of the current request.
        auth: Whether the caller may see and call the tools: may they create libraries.
    """
    adder = Adder(
        add_library=add_library,
        add_version=add_version,
        sync_library=sync_library,
        update_library_settings=update_library_settings,
        list_library_jobs=list_library_jobs,
        find_library=find_library,
        resolve_library_name=resolve_library_name,
        hosts=frozenset(h.lower() for h in hosts),
        resolve_host=resolve_host,
    )

    @mcp.tool(
        name="add_docs",
        annotations=ToolAnnotations(
            title="Add docs to the index",
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=True,
            open_world_hint=True,
        ),
        output_schema=None,
        auth=auth,
    )
    async def add_docs_tool(
        source: Annotated[
            str,
            Field(
                min_length=1,
                max_length=MAX_MCP_SOURCE,
                description=(
                    "An https:// git URL, 'owner/repo' on GitHub, or an indexed library's ID "
                    "or name"
                ),
            ),
        ],
        ref: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=255,
                description=(
                    "Tag, branch or commit; empty: the default branch of a new library, a "
                    "re-sync of an indexed one"
                ),
            ),
        ] = None,
        paths: Annotated[
            list[Annotated[str, Field(min_length=1, max_length=MAX_MCP_PATH)]] | None,
            Field(
                max_length=MAX_MCP_PATHS,
                description=(
                    "Include globs for a new library, or to replace those of a library with no "
                    "imported version (after a failed import); empty: its context7.json's"
                ),
            ),
        ] = None,
    ) -> ToolResult:
        """Queue the import of a library, or of a version of one, when docs are missing or stale.

        A new repository becomes a library; a ref of an indexed library becomes a version; no ref
        re-syncs its moved branches. A repeated call queues nothing and names what is there. Paths
        for a library with no imported version (its import found no articles) replace its paths
        and queue the import again; that needs the library's admin role. The import runs in the
        background: follow it with `import_status`.

        Args:
            source: The repository or the library.
            ref: The version to add.
            paths: What a new library, or one with no imported version, imports.

        Returns:
            The notice, then one line per version.
        """
        return tool_answer(await adder(source, ref, paths))

    @mcp.tool(
        name="import_status",
        annotations=ToolAnnotations(
            title="Follow imports",
            read_only_hint=True,
            idempotent_hint=True,
            open_world_hint=True,
        ),
        output_schema=None,
        auth=auth,
    )
    async def import_status_tool(
        job_id: Annotated[
            str | None,
            Field(
                min_length=1,
                max_length=MAX_NAME,
                description="A job ID from add_docs; empty: your latest jobs",
            ),
        ] = None,
    ) -> ToolResult:
        """Say how an import goes: its state, files done of total, and the error if it failed.

        Search the version once it is `succeeded`. After `no_articles` the answer also names the
        library's paths and the file types an import reads: fix the paths with `add_docs`.

        Args:
            job_id: The job.

        Returns:
            The notice, then one line per job.
        """
        if job_id is not None:
            job = await get_job(GetJobQuery(job_id=job_id))
            return tool_answer([await _explained(job)])
        account = caller()
        page = await list_jobs(ListJobsQuery(limit=STATUS_SCAN))
        # shortcut: only the newest STATUS_SCAN jobs are looked at; filter by person in the
        # query when list_jobs learns to.
        mine = [
            job
            for job in page.jobs
            if account is not None and job.created_by is not None and job.created_by.id == account
        ][:MAX_STATUS_JOBS]
        lines = [await _explained(job, with_id=True) for job in mine]
        return tool_answer(lines or ["no jobs of yours"])

    async def _explained(job: JobSummary, *, with_id: bool = False) -> str:
        """A job's line; after ``no_articles`` also the library's paths and the types read.

        Args:
            job: The job.
            with_id: Name the job too (in a list).

        Returns:
            The line.
        """
        line = status_line(job, with_id=with_id)
        if job.error_code != NoArticlesError.code:
            return line
        known = await find_library(job.library)
        return line if known is None else no_articles_line(line, known)
