"""Put ingestion's MCP tools on the HTTP MCP server, for the callers who may create libraries."""

from fastmcp import FastMCP
from fastmcp.server.auth import AuthContext

from exactdocs.bootstrap.access.caller import current_account_id
from exactdocs.bootstrap.bridges import CatalogKnownLibrary
from exactdocs.bootstrap.container import Container
from exactdocs.ingestion.adapters.driving.mcp import register_tools
from exactdocs.retrieval.dtos import ResolveLibraryNameQuery


def register_adding(mcp: FastMCP, container: Container) -> None:
    """Register ``add_docs`` and ``import_status`` for those who may create libraries (#613).

    Their ``auth`` runs the same ``can_create`` as ``POST /libraries`` on every request, so they
    are listed only to a caller who may create libraries now, and never to a token limited to
    some libraries. A request without a token (an in-process client) is not shown them either.

    Args:
        mcp: The HTTP MCP server.
        container: The wired application.
    """

    async def may_create(context: AuthContext) -> bool:
        """Whether the request's caller may create libraries.

        Args:
            context: The request's token and the tool.

        Returns:
            True for an authenticated caller ``can_create`` admits.
        """
        return context.token is not None and await container.access.can_create()

    async def resolve_name(name: str) -> str:
        """Resolve a library name to the one library it means.

        Args:
            name: The name.

        Returns:
            The library ID.
        """
        resolved = await container.retrieval.resolve_library_name(
            ResolveLibraryNameQuery(name=name)
        )
        return resolved.id

    ingestion = container.ingestion
    register_tools(
        mcp,
        add_library=ingestion.add_library,
        add_version=ingestion.add_version,
        sync_library=ingestion.sync_library,
        update_library_settings=ingestion.update_library_settings,
        get_job=ingestion.get_job,
        list_jobs=ingestion.list_jobs,
        list_library_jobs=ingestion.list_library_jobs,
        find_library=CatalogKnownLibrary(get_library=container.catalog.get_library).find,
        resolve_library_name=resolve_name,
        hosts=container.settings.mcp_import_hosts,
        resolve_host=container.resolve_host,
        caller=current_account_id,
        auth=may_create,
    )
