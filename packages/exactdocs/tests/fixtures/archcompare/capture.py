"""One isolated, model-free application run. Keep eval imports after the startup check."""

import asyncio
import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from itertools import count
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastmcp import Client

import exactdocs
import exactdocs_kernel
from exactdocs.bootstrap.constants import SKILL_PATH
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.mcp import build_mcp
from exactdocs.bootstrap.rest import v1_openapi_json
from exactdocs.bootstrap.settings import AiSettings, Settings
from exactdocs.retrieval.dtos import QueryDocsQuery, SearchDocsQuery
from exactdocs.retrieval.models import FallbackReason, RetrievalMode, TagMatch
from exactdocs.retrieval.use_cases import NoModelRoles
from exactdocs_kernel.clock import SystemClock
from fixture_import import LIBRARY, import_fixture
from fixture_repo import DocsRepo


async def queries(container: Container) -> dict[str, Any]:
    from retrieval_eval.dataset import load_dataset  # ruff: ignore[import-outside-top-level]
    from retrieval_eval.evaluators import RECALL_AT  # ruff: ignore[import-outside-top-level]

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


async def tools(container: Container) -> dict[str, Any]:
    async with Client(build_mcp(container)) as mcp:
        definitions = await mcp.list_tools()
        payloads = {}
        for name, arguments in (
            ("list_libraries", {}),
            ("search_docs", {"library": LIBRARY, "query": "snake_case"}),
            ("query-docs", {"libraryId": f"{LIBRARY}/v1.3.0", "query": "snake_case"}),
        ):
            result = await mcp.call_tool(name, arguments)
            payloads[name] = {
                "structured": result.structured_content,
                "content": [block.model_dump(mode="json") for block in result.content],
            }
        return {
            "definitions": [tool.model_dump(mode="json") for tool in definitions],
            "calls": payloads,
        }


async def run(repo: Path) -> dict[str, Any]:
    # Explicit BM25 for ranking and unavailable hybrid for the default packing path.
    settings = Settings(ai=AiSettings(mode=RetrievalMode.HYBRID))
    container = Container.build(settings, model_roles=NoModelRoles())
    app = create_app(container)
    async with container.running(jobs=False):
        lazy = ("openai", "anthropic", "pydantic_ai", "google.genai", "fastembed", "onnxruntime")
        assert not set(lazy).intersection(sys.modules), "startup imported a model SDK"
        # Fix the import clock so MCP returns the same timestamps without masking fields.
        ticks = (datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=i) for i in count())
        with patch.object(SystemClock, "now", side_effect=ticks):
            await import_fixture(container, DocsRepo(repo, repo.as_uri(), ""))
        spec = v1_openapi_json(app)
        return {
            "openapi": json.loads(spec),
            "openapi_bytes": hashlib.sha256(spec.encode()).hexdigest(),
            "mcp": await tools(container),
            "queries": await queries(container),
        }


def capture(repository: str) -> None:
    for package in (exactdocs, exactdocs_kernel):
        assert package.__file__
        assert Path(package.__file__).is_relative_to(Path.cwd() / "packages")
    results = asyncio.run(run(Path(repository)))
    packages = Path.cwd() / "packages"
    results["skill_path"] = str(SKILL_PATH.relative_to(packages))
    results["resources"] = {
        str(path.relative_to(packages)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in packages.glob("*/src/**/*")
        if path.is_file() and path.suffix not in {".py", ".pyc"}
    }
    Path("snapshot.json").write_text(json.dumps(results, allow_nan=False), encoding="utf-8")
