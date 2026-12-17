"""Model-free probes. Each application import must work in both revisions."""

import asyncio
import hashlib
import json
import sys
from datetime import timedelta
from itertools import count
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastmcp import Client

from archcompare.constants import (
    API_LIBRARY,
    EPOCH,
    FIXTURE_URI,
    LISTING_TEXT,
    REFERENCE_LIBRARY,
    RESOLVE_CASES,
    TOOL_CALLS,
)


def write(output: Path, data: dict[str, Any]) -> None:
    """Keep JSON separate from application logs.

    Args:
        output: Snapshot destination.
        data: Captured fields or an import failure.
    """
    output.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")


# Treat the whole application import surface as one probe.
try:  # ruff: ignore[too-many-statements-in-try-clause]
    import exactdocs
    import exactdocs_kernel
    from exactdocs.bootstrap.constants import SKILL_PATH
    from exactdocs.bootstrap.container import Container
    from exactdocs.bootstrap.http import create_app
    from exactdocs.bootstrap.mcp import build_mcp

    # shortcut: a base from before #946 has these in bootstrap's constants (a base from before #905
    # has no serving package at all), and the comparison runs this probe on it; drop the fallback
    # once no open pull request forks from before #946 (#955).
    try:
        from exactdocs.bootstrap.serving.constants import WEB_DIST
        from exactdocs.bootstrap.storage.constants import MIGRATIONS
    except ModuleNotFoundError as error:
        if error.name not in {
            "exactdocs.bootstrap.serving",
            "exactdocs.bootstrap.serving.constants",
        }:
            raise
        from exactdocs.bootstrap.constants import (
            MIGRATIONS,  # ty: ignore[missing-module-member]
            WEB_DIST,  # ty: ignore[missing-module-member]
        )

    # shortcut: a base from before #905 has rest at the top of bootstrap, and the comparison runs
    # this probe on it; drop the fallback once no open pull request forks from before #905 (#921).
    try:
        from exactdocs.bootstrap.serving.rest import v1_openapi_json
    except ModuleNotFoundError as error:
        if error.name != "exactdocs.bootstrap.serving":
            raise
        from exactdocs.bootstrap.rest import v1_openapi_json  # ty: ignore[import-not-found]
    from exactdocs.bootstrap.settings import AiSettings, Settings
    from exactdocs.catalog.dtos import (
        ActivateManifestCommand,
        RefKind,
        StoreManifestCommand,
        UpdateLibraryCommand,
    )
    from exactdocs.retrieval.dtos import QueryDocsQuery, SearchDocsQuery
    from exactdocs.retrieval.models import FallbackReason, RetrievalMode, TagMatch
    from exactdocs.retrieval.use_cases import NoModelRoles

    # shortcut: a base from before #977 takes retrieval's stand-ins as loose arguments of
    # Container.build, and the comparison runs this probe on it; drop the fallback once no open
    # pull request forks from before #977.
    try:
        from exactdocs.bootstrap.ai.stand_ins import RetrievalStandIns

        STAND_INS: dict[str, Any] = {"retrieval": RetrievalStandIns(model_roles=NoModelRoles())}
    except ModuleNotFoundError as error:
        if error.name != "exactdocs.bootstrap.ai.stand_ins":
            raise
        STAND_INS = {"model_roles": NoModelRoles()}
    from exactdocs_kernel import SystemClock
    from fixture_import import LIBRARY, import_fixture
    from fixture_repo import DocsRepo
    from retrieval_eval.dataset import load_dataset
    from retrieval_eval.evaluators import RECALL_AT
except ImportError as exc:
    write(Path(sys.argv[1]), {"probe_error": str(exc)})
    raise SystemExit(0) from exc


async def queries(container: Container) -> dict[str, Any]:
    """Exercise BM25 ranking and the offline fallback path.

    Args:
        container: Running application with the fixture imported.

    Returns:
        Ordered hits and packed sections keyed by dataset case.
    """
    results = {}
    for case in load_dataset().cases:
        question = case.inputs
        ranked = await container.retrieval.search_docs(
            SearchDocsQuery(
                library=LIBRARY,
                ref=question.version,
                query=question.query,
                tags=list(question.tags),
                tags_match=TagMatch(question.tags_match),
                limit=max(RECALL_AT),
                mode="bm25",
            )
        )
        packed = await container.retrieval.query_docs(
            QueryDocsQuery(library_id=f"{LIBRARY}/{question.version}", query=question.query)
        )
        assert packed.fallback_reason is FallbackReason.MODE_UNAVAILABLE
        assert case.name
        assert case.name not in results
        results[case.name] = {
            "ranked": ranked.model_dump(mode="json"),
            "packed": packed.model_dump(mode="json"),
        }
    assert results
    return results


async def call(client: Client, name: str, arguments: dict[str, str]) -> dict[str, Any]:
    """Capture structured data and every content block in wire order."""
    result = await client.call_tool(name, arguments)
    return {
        "structured": result.structured_content,
        "content": [block.model_dump(mode="json") for block in result.content],
    }


async def listings(container: Container, repo: DocsRepo) -> dict[str, Any]:
    """Add two libraries whose names and query hits disagree, once the other probes are captured.

    Args:
        container: Running application with the fixture imported and already probed.
        repo: The fixture repository.

    Returns:
        Responses of resolve-library-id keyed by case.
    """
    await import_fixture(container, repo, library=API_LIBRARY, include="docs/api/")
    await import_fixture(container, repo, library=REFERENCE_LIBRARY, include="docs/reference/")
    catalog = container.catalog
    for library, (title, description) in LISTING_TEXT.items():
        await catalog.update_library(
            UpdateLibraryCommand(id=library, title=title, description=description)
        )
    # 48 empty tags beside the three imported refs: one more than a listing shows.
    for number in range(48):
        stored = await catalog.store_manifest(
            StoreManifestCommand(
                library=API_LIBRARY,
                ref=f"v0.1.{number}",
                kind=RefKind.TAG,
                commit_sha=f"{number:040x}",
                articles=[],
            )
        )
        await catalog.activate_manifest(ActivateManifestCommand(manifest_id=stored.manifest_id))
    async with Client(build_mcp(container)) as mcp:
        return {
            case: await call(mcp, "resolve-library-id", arguments)
            for case, arguments in RESOLVE_CASES.items()
        }


async def tools(container: Container) -> dict[str, Any]:
    """Read MCP contracts through the client.

    Args:
        container: Running application with the fixture imported.

    Returns:
        Tool definitions and responses indexed by public tool name.
    """
    async with Client(build_mcp(container)) as mcp:
        definitions = await mcp.list_tools()
        payloads = {
            name: await call(mcp, name, arguments) for name, arguments in TOOL_CALLS.items()
        }
        return {
            "definitions": {tool.name: tool.model_dump(mode="json") for tool in definitions},
            "calls": payloads,
        }


async def run(repo: Path) -> dict[str, Any]:
    """Start a fresh application with the same import clock for each revision.

    Args:
        repo: Local Git repository holding the fixture.

    Returns:
        Generated API, MCP calls and retrieval results.
    """
    # Explicit BM25 for ranking and unavailable hybrid for the default packing path.
    settings = Settings(ai=AiSettings(mode=RetrievalMode.HYBRID))
    container = Container.build(settings, **STAND_INS)
    app = create_app(container)
    fixture = DocsRepo(repo, repo.as_uri(), "")
    async with container.running(jobs=False):
        # Fix the import clock so MCP returns the same timestamps without masking fields.
        ticks = (EPOCH + timedelta(seconds=i) for i in count())
        with patch.object(SystemClock, "now", side_effect=ticks):
            await import_fixture(container, fixture)
        spec = v1_openapi_json(app)
        mcp = await tools(container)
        ranked = await queries(container)
        with patch.object(SystemClock, "now", side_effect=ticks):
            mcp["calls"].update(await listings(container, fixture))
    return {
        "openapi": json.loads(spec),
        "openapi_bytes": hashlib.sha256(spec.encode()).hexdigest(),
        "mcp": mcp,
        "queries": ranked,
    }


def capture(repository: Path) -> dict[str, Any]:
    """Record all paths relative to the extracted tree, even when web assets are absent.

    Args:
        repository: Shared read-only fixture repository.

    Returns:
        Application results, resource locations and content hashes.
    """
    packages = Path.cwd() / "packages"
    for package in (exactdocs, exactdocs_kernel):
        assert package.__file__
        assert Path(package.__file__).is_relative_to(packages)
    results = asyncio.run(run(repository))
    results["paths"] = {
        "skill": str(SKILL_PATH.relative_to(packages)),
        "web": str(WEB_DIST.relative_to(packages)),
        "migrations": str(MIGRATIONS.relative_to(packages)),
    }
    results["resources"] = {
        str(path.relative_to(packages)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in packages.glob("*/src/**/*")
        if path.is_file()
        and path.suffix != ".pyc"
        and path.name != "README.md"  # generated from docstrings (#895), not in the wheels
        and (path.suffix != ".py" or path.is_relative_to(MIGRATIONS))
    }
    # The same URL occurs in both structured fields and embedded JSON text.
    return json.loads(
        json.dumps(results, allow_nan=False).replace(repository.as_uri(), FIXTURE_URI)
    )


if __name__ == "__main__":
    write(Path(sys.argv[1]), capture(Path(sys.argv[2])))
