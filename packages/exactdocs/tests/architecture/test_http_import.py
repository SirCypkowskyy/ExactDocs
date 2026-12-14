"""Loading the retrieval HTTP router should not load an MCP server or its UI."""

import asyncio
import sys


async def test_http_can_load_without_the_mcp_presentation_stack() -> None:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        "import sys; import exactdocs.retrieval.adapters.driving.http; print(*sys.modules)",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await process.communicate()
    assert process.returncode == 0, err.decode()
    loaded = set(out.decode().split())
    assert "exactdocs.retrieval.adapters.driving.http" in loaded
    assert not loaded.intersection(
        {"exactdocs.retrieval.adapters.driving.mcp", "mcp", "fastmcp", "prefab_ui"}
    )
