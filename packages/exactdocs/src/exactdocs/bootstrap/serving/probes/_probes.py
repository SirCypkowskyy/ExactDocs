"""The probes' router, and the checks to settle when the app stops."""

import asyncio
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter

from exactdocs.bootstrap.serving.constants import PROBE_SETTLE_SECONDS
from exactdocs.bootstrap.serving.probes._one_check import OneCheckAtATime


@dataclass(frozen=True, slots=True, kw_only=True)
class Probes:
    """The probes' router, and the database checks they may leave running."""

    router: APIRouter
    """Serves ``/healthz`` (and its alias ``/api/health``) and ``/readyz``."""
    checks: tuple[OneCheckAtATime[Any], ...]
    """Each probe's check runner."""

    async def settle(self, grace: float = PROBE_SETTLE_SECONDS) -> None:
        """Wait for the checks still in flight; cancel those that outlast ``grace``.

        Call it before the engine is disposed: a check left running would give its connection
        back to the discarded pool, which never closes it. It returns within about ``2 * grace``
        (the checks settle side by side); see ``OneCheckAtATime.settle``. (A grace rather than
        an ``asyncio.timeout`` around the call: the bound is the method's own, and cancelling
        ``settle`` only cancels the checks without waiting for them.)

        Args:
            grace: Seconds each check gets to finish before it is cancelled, and again after.
        """
        await asyncio.gather(*(check.settle(grace) for check in self.checks))
