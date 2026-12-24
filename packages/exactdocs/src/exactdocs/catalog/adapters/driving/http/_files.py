"""The routes that serve repository images: those of a version and a library's logo."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from exactdocs.catalog.constants import _ASSET_HEADERS, _LOGO_CACHED, _SVG
from exactdocs.catalog.dtos import (
    GetAssetQuery,
    GetLogoQuery,
)
from exactdocs.catalog.ports.driving import (
    GetAsset,
    GetLogo,
)
from exactdocs_kernel import MAX_NAME, MAX_PATH


def asset_router(get_asset: GetAsset) -> APIRouter:
    """Build the route that serves the images of a version (see ``_ASSET_HEADERS``).

    Args:
        get_asset: Reads one image.

    Returns:
        The router.
    """
    router = APIRouter(tags=["catalog"])

    @router.get(
        "/{owner}/{repo}/asset",
        response_class=Response,
        responses={
            200: {
                "description": "The image's bytes, with the type sniffed when it was imported.",
                "content": {
                    "image/png": {},
                    "image/jpeg": {},
                    "image/gif": {},
                    "image/webp": {},
                    _SVG: {},
                },
            },
            304: {"description": "The caller's copy (`If-None-Match`) is current."},
        },
    )
    async def get_version_asset(
        request: Request,
        owner: str,
        repo: str,
        path: Annotated[
            str,
            Query(
                min_length=1,
                max_length=MAX_PATH,
                description="Repository path of the image, as the article resolves it.",
            ),
        ],
        ref: str | None = None,
    ) -> Response:
        """Serve an image an article of the version references (no ref: the default version).

        Content-addressed: the `ETag` is the git blob SHA. An SVG is served as an attachment (an
        `<img>` still shows it) under a CSP that forbids scripts and any request.

        Args:
            request: The request, for its `If-None-Match` header.
            owner: The library ID's owner.
            repo: The library ID's repository.
            path: The image's path in the repository.
            ref: Exact imported ref; none: the default version.

        Returns:
            The image's bytes, or a 304 when the caller's copy is current.
        """
        sent = request.headers.get("if-none-match", "")
        known = [t.strip().removeprefix("W/").strip('"') for t in sent.split(",") if t.strip()]
        asset = await get_asset(
            GetAssetQuery(library=f"/{owner}/{repo}", ref=ref, path=path, known_blob_shas=known)
        )
        etag = f'"{asset.blob_sha}"'
        headers = {**_ASSET_HEADERS, "ETag": etag}
        if asset.content_type == _SVG:
            headers["Content-Disposition"] = 'attachment; filename="image.svg"'
        if asset.unchanged:
            return Response(status_code=304, headers=headers)
        return Response(asset.data, media_type=asset.content_type, headers=headers)

    return router


def logo_router(get_logo: GetLogo) -> APIRouter:
    """Build the route that serves a library's logo (#504; see ``_ASSET_HEADERS``).

    Args:
        get_logo: Reads a library's logo.

    Returns:
        The router.
    """
    router = APIRouter(tags=["catalog"])

    @router.get(
        "/{owner}/{repo}/logo",
        response_class=Response,
        responses={
            200: {
                "description": (
                    "The logo's bytes: a PNG, JPEG or WebP as the repository has it, or an SVG as "
                    "the importer cleaned it."
                ),
                "content": {"image/png": {}, "image/jpeg": {}, "image/webp": {}, _SVG: {}},
            },
            304: {"description": "The caller's copy (`If-None-Match`) is current."},
        },
    )
    async def get_library_logo(
        request: Request,
        owner: str,
        repo: str,
        v: Annotated[
            str | None,
            Query(
                max_length=MAX_NAME,
                description=(
                    "The library's `logo` version: when it is the current one, the answer may be "
                    "cached for a year (the URL changes with the logo)."
                ),
            ),
        ] = None,
    ) -> Response:
        """Serve the library's project logo, found by the importer in its default version.

        From ExactDocs' own origin, never from the repository's host. The `ETag` is the logo's
        version (the library's `logo` field). Asked for with `?v=` set to that version, it is
        cached for a year; otherwise the browser asks again (`no-cache`) and gets a 304 while the
        logo is the same. An SVG is served as an attachment (an `<img>` still shows it) under a
        CSP that forbids scripts and any request. 404 `not_found` when the library has no logo.

        Args:
            request: The request, for its `If-None-Match` header.
            owner: The library ID's owner.
            repo: The library ID's repository.
            v: The logo version the caller expects.

        Returns:
            The logo's bytes, or a 304 when the caller's copy is current.
        """
        sent = request.headers.get("if-none-match", "")
        known = [t.strip().removeprefix("W/").strip('"') for t in sent.split(",") if t.strip()]
        logo = await get_logo(GetLogoQuery(library=f"/{owner}/{repo}", known_digests=known))
        headers = {**_ASSET_HEADERS, "ETag": f'"{logo.digest}"'}
        if v == logo.digest:
            headers["Cache-Control"] = _LOGO_CACHED
        if logo.content_type == _SVG:
            headers["Content-Disposition"] = 'attachment; filename="logo.svg"'
        if logo.unchanged:
            return Response(status_code=304, headers=headers)
        return Response(logo.data, media_type=logo.content_type, headers=headers)

    return router
