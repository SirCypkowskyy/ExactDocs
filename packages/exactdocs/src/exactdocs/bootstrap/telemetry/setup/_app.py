"""What the HTTP app and stdio MCP turn on: the SDK, ``/metrics`` and the untraced paths."""

import hmac
import importlib
import logging
from collections.abc import MutableMapping
from http import HTTPStatus
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import SecretStr

from exactdocs.bootstrap.serving.error_response import ErrorResponse
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.telemetry.constants import (
    METRICS_PATH,
    OTLP_ENDPOINT_VARIABLE,
    SDK_MODULE,
    UNTRACED_PATHS,
)

logger = logging.getLogger(__name__)


def start_telemetry(settings: Settings, *, scraped: bool = False) -> None:
    """Set up the SDK when ``EXACTDOCS_TELEMETRY=otlp`` or ``EXACTDOCS_METRICS`` asks; else nothing.

    The providers are process-wide and OpenTelemetry does not let them be replaced: a second app
    built in the same process (tests) keeps what the first set up, its query-text setting
    included, and a warning says so. Run each telemetry configuration in a process of its own.

    Args:
        settings: The runtime configuration.
        scraped: The process serves ``/metrics`` (HTTP), so ``EXACTDOCS_METRICS`` applies; stdio
            MCP has nowhere to serve them.
    """
    otlp_on = settings.telemetry == "otlp"
    prometheus_on = scraped and settings.metrics
    if not (otlp_on or prometheus_on):
        return
    # Loaded here, not imported at the top: with both off the SDK is never loaded.
    sdk = importlib.import_module(SDK_MODULE)
    if otlp_on and not sdk.exports("TRACES"):
        logger.warning(
            "EXACTDOCS_TELEMETRY=otlp, but no OTLP endpoint is set (%s): no traces are exported",
            OTLP_ENDPOINT_VARIABLE,
        )
    try:
        network = settings.outbound()
    except ValueError:
        network = None  # the container's build says what is wrong with them, and stops
    configured = sdk.configure_sdk(
        otlp=otlp_on,
        prometheus=prometheus_on,
        record_query_text=settings.telemetry_query_text,
        network=network,
    )
    if not configured:
        logger.warning("telemetry was already set up in this process; it is left as it is")


def build_metrics_router(*, token: SecretStr | None = None) -> APIRouter:
    """``GET /metrics``: the Prometheus text exposition, for an app with ``EXACTDOCS_METRICS`` on.

    No account sign-in (Prometheus has none): with ``token`` (``EXACTDOCS_METRICS_TOKEN``) a
    scrape must send it as a bearer token, else it gets 401; without, anyone who reaches the port
    may scrape. The Host allowlist applies either way, as everywhere but the probes. The metrics
    hold no query text, library, user or caller: request metrics are by route template, search
    metrics by search, stage and mode, job metrics by kind.

    Args:
        token: The bearer token a scrape must send; ``None``: none is needed.

    Returns:
        The router.
    """
    router = APIRouter()
    expected = token.get_secret_value().encode() if token else None

    @router.get(METRICS_PATH, include_in_schema=False)
    def scrape(request: Request) -> Response:  # sync: collecting is CPU work, in the thread pool
        """Collect the metrics and render them for Prometheus, if the scrape may have them.

        Args:
            request: The scrape.

        Returns:
            The text exposition, or 401 when a token is configured and was not sent.
        """
        if expected is not None:
            scheme, _, sent = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not hmac.compare_digest(sent.encode(), expected):
                body = ErrorResponse(
                    error="unauthenticated",
                    detail="send EXACTDOCS_METRICS_TOKEN as a bearer token to scrape /metrics",
                    request_id=request.state.request_id,
                )
                headers = {"WWW-Authenticate": "Bearer"}
                return JSONResponse(body.model_dump(), HTTPStatus.UNAUTHORIZED, headers)
        body, content_type = importlib.import_module(SDK_MODULE).exposition()
        return Response(content=body, media_type=content_type)

    return router


def is_untraced(scope: MutableMapping[str, Any]) -> bool:
    """Tell FastAPI's built-in OpenTelemetry which requests get no span and no request metric.

    Those are the health checks and the metrics scrapes, which poll on a timer.

    Args:
        scope: The ASGI scope of the request.

    Returns:
        Whether the request is a health check or a scrape.
    """
    return scope.get("path") in UNTRACED_PATHS
