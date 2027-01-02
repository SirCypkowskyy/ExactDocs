"""The settings that bound a preview's tree listing and an import's fetch (#694)."""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager

import httpx
import pytest
from pydantic import ValidationError

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.ingestion.adapters.driven.git_cli import GitCli
from exactdocs.ingestion.adapters.driven.github_app import GitHubAppGit
from exactdocs.ingestion.constants import (
    MAX_FETCH_BYTES,
    MAX_FETCH_FILES,
    MAX_TREE_LISTING_BYTES,
)
from exactdocs.ingestion.use_cases import PreviewRepositoryUseCase
from fixture_repo import DocsRepo

pytestmark = pytest.mark.usefixtures("demo_catalog")

SETTINGS = {
    "max_tree_listing_bytes": "EXACTDOCS_MAX_TREE_LISTING_BYTES",
    "max_fetch_files": "EXACTDOCS_MAX_FETCH_FILES",
    "max_fetch_bytes": "EXACTDOCS_MAX_FETCH_BYTES",
}


@asynccontextmanager
async def serving(
    demo_catalog: dict[str, str], settings: Settings
) -> AsyncGenerator[httpx.AsyncClient]:
    container = Container.build(settings)  # the real system git, built from the settings
    async with (
        container.running(),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://localhost",
            cookies=demo_catalog,
        ) as client,
    ):
        yield client


def test_the_defaults_are_the_gateway_s() -> None:
    settings = Settings()

    assert (
        settings.max_tree_listing_bytes,
        settings.max_fetch_files,
        settings.max_fetch_bytes,
    ) == (
        MAX_TREE_LISTING_BYTES,
        MAX_FETCH_FILES,
        MAX_FETCH_BYTES,
    )
    assert (MAX_TREE_LISTING_BYTES, MAX_FETCH_FILES, MAX_FETCH_BYTES) == (
        64 * 2**20,
        250_000,
        2 * 2**30,
    )


@pytest.mark.parametrize(("field", "variable"), SETTINGS.items())
def test_each_limit_is_read_from_its_variable(
    monkeypatch: pytest.MonkeyPatch, field: str, variable: str
) -> None:
    monkeypatch.setenv(variable, "12345")

    assert getattr(Settings(), field) == 12345


@pytest.mark.parametrize(("field", "variable"), SETTINGS.items())
@pytest.mark.parametrize("value", ["0", "-1"])
def test_a_limit_below_one_stops_the_start(
    monkeypatch: pytest.MonkeyPatch, field: str, variable: str, value: str
) -> None:
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError, match=field):
        Settings()


async def test_limits_above_the_defaults_reach_the_container_s_git() -> None:
    settings = Settings(
        max_tree_listing_bytes=MAX_TREE_LISTING_BYTES * 2,
        max_fetch_files=300_000,
        max_fetch_bytes=MAX_FETCH_BYTES * 3,
    )
    container = Container.build(settings)  # the real system git, built from the settings
    try:
        preview = container.ingestion.preview_repository
    finally:
        await container.engine.dispose()

    assert isinstance(preview, PreviewRepositoryUseCase)
    assert isinstance(preview.tree, GitHubAppGit)
    git = preview.tree.git
    assert isinstance(git, GitCli)
    assert (git.max_tree_listing_bytes, git.max_fetch_files, git.max_fetch_bytes) == (
        128 * 2**20,
        300_000,
        6 * 2**30,
    )


async def test_the_preview_reads_its_listing_cap_from_the_settings(
    demo_catalog: dict[str, str], docs_repo: DocsRepo
) -> None:
    async with serving(demo_catalog, Settings(max_tree_listing_bytes=64)) as client:
        response = await client.post(
            "/api/v1/repositories/preview", json={"url": docs_repo.file_url, "ref": "v1.4.0"}
        )

    assert response.status_code == 422, response.text
    body = response.json()
    assert body["error"] == "repository_too_large"
    assert "larger than 64 bytes" in body["detail"]
    assert "EXACTDOCS_MAX_TREE_LISTING_BYTES" in body["detail"]


@pytest.mark.parametrize(
    ("settings", "named"),
    [
        (lambda: Settings(max_fetch_files=3), "more than 3 files (EXACTDOCS_MAX_FETCH_FILES)"),
        (lambda: Settings(max_fetch_bytes=1000), "than 1000 bytes (EXACTDOCS_MAX_FETCH_BYTES)"),
    ],
)
async def test_an_import_reads_its_fetch_limits_from_the_settings(
    demo_catalog: dict[str, str],
    docs_repo: DocsRepo,
    settings: Callable[[], Settings],
    named: str,
) -> None:
    async with serving(demo_catalog, settings()) as client:
        added = await client.post(
            "/api/v1/libraries",
            json={"url": docs_repo.file_url, "ref": "v1.3.0", "include_paths": ["docs/"]},
        )
        assert added.status_code == 201, added.text
        for _ in range(1000):
            job = (await client.get(f"/api/v1/jobs/{added.json()['job_id']}")).json()
            if job["state"] in {"failed", "succeeded"}:
                break
            await asyncio.sleep(0.02)

    assert (job["state"], job["error_code"]) == ("failed", "repository_too_large"), job
    assert named in job["error"], job
