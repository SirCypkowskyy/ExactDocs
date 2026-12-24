"""What the app adds for the probes: their routes, and the Host check that lets them through."""

from dataclasses import dataclass
from functools import partial
from http import HTTPStatus
from typing import Self

from fastapi import APIRouter, Request, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from exactdocs.bootstrap.serving.constants import (
    HEALTH_ALIAS_PATH,
    HOST_TRUSTED,
    LIVENESS_DATABASE_SECONDS,
    LIVENESS_PATH,
    PROBE_METHODS,
    PROBE_PATHS,
    READINESS_PATH,
    READINESS_TIMEOUT_SECONDS,
    READINESS_UNREACHABLE,
    UNTRUSTED_HOST,
)
from exactdocs.bootstrap.serving.probed import ProbedInstance
from exactdocs.bootstrap.serving.probes._alive import Alive
from exactdocs.bootstrap.serving.probes._database import (
    database_details,
    not_ready_because,
    unknown_health,
)
from exactdocs.bootstrap.serving.probes._health import Health
from exactdocs.bootstrap.serving.probes._host import discard, mark_trusted
from exactdocs.bootstrap.serving.probes._one_check import OneCheckAtATime
from exactdocs.bootstrap.serving.probes._probes import Probes
from exactdocs.bootstrap.serving.probes._readiness import Readiness
from exactdocs.bootstrap.storage import database


def build_probes(container: ProbedInstance) -> Probes:
    """Liveness and readiness probes, outside ``/api/v1``: no sign-in, no setup guard.

    Args:
        container: The instance whose database the probes ask.

    Returns:
        The router serving ``/healthz`` (and its alias ``/api/health``) and ``/readyz``, and
        what settles their checks when the app stops.
    """
    router = APIRouter(tags=["system"])
    head = database.schema_head()
    methods = sorted(PROBE_METHODS)
    details = OneCheckAtATime(
        check=partial(database_details, container), budget=LIVENESS_DATABASE_SECONDS
    )
    readiness_check = OneCheckAtATime(
        check=partial(not_ready_because, container, head), budget=READINESS_TIMEOUT_SECONDS
    )

    @router.api_route(LIVENESS_PATH, methods=methods)
    @router.api_route(HEALTH_ALIAS_PATH, methods=methods)
    async def health(request: Request) -> Health | Alive:
        """Liveness: answers 200 while the process runs, whatever the database does.

        Args:
            request: The request; a probe with an untrusted ``Host`` gets no details.

        Returns:
            The version and what the database says about its schema, search index and vector
            store, or only ``status`` for an untrusted ``Host``.
        """
        if getattr(request.state, UNTRUSTED_HOST, False):
            return Alive(status="ok")
        try:
            return await details()
        except TimeoutError:
            return unknown_health()

    @router.api_route(READINESS_PATH, methods=methods, responses={503: {"model": Readiness}})
    async def readiness(response: Response) -> Readiness:
        """Readiness: 200 when the database answers at this build's schema, 503 otherwise.

        Args:
            response: The response, whose status turns 503 when not ready.

        Returns:
            Whether the instance is ready, and why not.
        """
        try:
            reason = await readiness_check()
        except TimeoutError:
            reason = READINESS_UNREACHABLE
        if reason is None:
            return Readiness(status="ready")
        response.status_code = HTTPStatus.SERVICE_UNAVAILABLE
        return Readiness(status="not_ready", reason=reason)

    return Probes(router=router, checks=(details, readiness_check))


@dataclass(frozen=True, slots=True, kw_only=True)
class ProbeAwareHostCheck:
    """Starlette's Host check for every request, except exact ``GET``/``HEAD`` probe requests.

    A probe from an untrusted ``Host`` (a Kubernetes ``httpGet`` sends the pod IP) is served,
    marked so that liveness answers only ``{"status": "ok"}``: the probes change nothing, read
    no cookies, and give a DNS-rebinding page nothing it could use.
    """

    app: ASGIApp
    """The app behind the check."""
    guarded: ASGIApp
    """``app`` behind Starlette's Host check: where every other request goes."""
    checker: ASGIApp
    """Starlette's Host check in front of a marker: tells whether it accepts a Host."""

    @classmethod
    def wrap(cls, app: ASGIApp, *, trusted_hosts: list[str]) -> Self:
        """Put the check in front of ``app`` (a middleware factory for ``add_middleware``).

        Args:
            app: The app to protect.
            trusted_hosts: Host names (and ``*.domain`` patterns) the app answers to.

        Returns:
            The middleware.
        """
        return cls(
            app=app,
            guarded=TrustedHostMiddleware(app, allowed_hosts=trusted_hosts),
            checker=TrustedHostMiddleware(mark_trusted, allowed_hosts=trusted_hosts),
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve a probe request whatever its Host; check the Host of every other request.

        Args:
            scope: The ASGI scope.
            receive: The ASGI receive channel.
            send: The ASGI send channel.
        """
        if not (
            scope["type"] == "http"
            and scope["method"] in PROBE_METHODS
            and scope["path"] in PROBE_PATHS
        ):
            await self.guarded(scope, receive, send)
            return
        probe: Scope = {**scope}
        await self.checker(probe, receive, discard)
        if not probe.get(HOST_TRUSTED, False):
            scope = {**scope, "state": {**scope.get("state", {}), UNTRUSTED_HOST: True}}
        await self.app(scope, receive, send)
