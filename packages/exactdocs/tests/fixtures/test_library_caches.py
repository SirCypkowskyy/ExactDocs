import gc

import httpx

import library_caches
from app_lifespan import serving
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings


def _containers() -> int:
    gc.collect()
    return sum(isinstance(found, Container) for found in gc.get_objects())


async def _build_serve_and_drop() -> None:
    app = create_app(Container.build(Settings()))
    transport = httpx.ASGITransport(app=app)
    async with (
        serving(app),
        httpx.AsyncClient(transport=transport, base_url="http://localhost") as client,
    ):
        assert (await client.get("/api/v1/openapi.json")).status_code == 200


async def test_an_app_and_its_container_are_freed_once_the_caches_are_cleared() -> None:
    before = _containers()  # a wider-scoped fixture of another test may hold one
    for _ in range(2):
        await _build_serve_and_drop()

    library_caches.clear()

    assert _containers() == before
