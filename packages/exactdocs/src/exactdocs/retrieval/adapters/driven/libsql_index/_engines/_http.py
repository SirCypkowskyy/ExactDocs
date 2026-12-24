"""The engine of a libSQL server."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx2

from exactdocs.retrieval.adapters.driven.libsql_index._engines._errors import StatementError
from exactdocs.retrieval.adapters.driven.libsql_index._engines._protocol import Row, Statement
from exactdocs.retrieval.adapters.driven.libsql_index._engines._values import (
    hrana_value,
    python_value,
)
from exactdocs.retrieval.constants._embedded import LIBSQL_BACKEND, LIBSQL_DEFAULT_TIMEOUT_SECONDS
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs_kernel import OutboundNetwork


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- the open client
class HttpEngine:
    """A libSQL server (``sqld``, Turso) over its HTTP API: one pipeline request per call."""

    url: str
    """The server's base URL, ``http(s)://host[:port]``."""
    token: str | None = field(default=None, repr=False)
    """The JWT sent as ``Authorization: Bearer``; ``None`` for a server without auth."""
    timeout: float = LIBSQL_DEFAULT_TIMEOUT_SECONDS
    """Seconds one request may take."""
    network: OutboundNetwork = field(default_factory=OutboundNetwork)
    """The outbound proxy, NO_PROXY and CA bundle (#538); the environment is not read."""
    client: httpx2.AsyncClient | None = field(default=None, init=False, repr=False)
    """The open client, between ``open`` and ``close``."""

    async def open(self) -> None:
        """Make the client (the backend then checks that the server answers)."""
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        self.client = httpx2.AsyncClient(
            base_url=self.url,
            headers=headers,
            timeout=self.timeout,
            follow_redirects=False,
            proxy=self.network.proxy_for(self.url),
            verify=self.network.tls_context() or True,
            trust_env=False,
        )

    async def close(self) -> None:
        """Close the client."""
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    async def run(self, statements: Sequence[Statement], *, atomic: bool) -> list[list[Row]]:
        """Send the statements as one batch; a transaction when ``atomic``.

        Each step runs only if the one before succeeded; an atomic batch is wrapped in
        ``BEGIN IMMEDIATE`` ... ``COMMIT``, with a ``ROLLBACK`` when the commit did not happen.

        Args:
            statements: The SQL and its positional arguments, each.
            atomic: Run them in one write transaction.

        Returns:
            Each statement's rows.

        Raises:
            StatementError: A statement failed.
        """
        if not statements:
            return []
        wrapped = [("BEGIN IMMEDIATE", ()), *statements, ("COMMIT", ())] if atomic else statements
        steps: list[dict[str, object]] = []
        for index, (sql, args) in enumerate(wrapped):
            step: dict[str, object] = {"stmt": {"sql": sql, "args": [hrana_value(a) for a in args]}}
            if index:
                step["condition"] = {"type": "ok", "step": index - 1}
            steps.append(step)
        if atomic:
            committed = {"type": "ok", "step": len(wrapped) - 1}
            steps.append(
                {"stmt": {"sql": "ROLLBACK"}, "condition": {"type": "not", "cond": committed}}
            )
        result = await self._post(
            {"requests": [{"type": "batch", "batch": {"steps": steps}}, {"type": "close"}]}
        )
        errors = result.get("step_errors") or []
        failed = next((e for e in errors[: len(wrapped)] if e), None)
        if failed is not None:
            raise StatementError(str(failed.get("message", "a statement failed")))
        results = result["step_results"][1 : len(wrapped) - 1] if atomic else result["step_results"]
        return [[tuple(python_value(v) for v in row) for row in r["rows"]] for r in results]

    async def _post(self, body: Mapping[str, object]) -> Mapping[str, Any]:
        """Send one pipeline request and return its batch's result.

        Args:
            body: The pipeline request.

        Returns:
            The batch's ``step_results`` and ``step_errors``.

        Raises:
            IndexBackendUnavailableError: No answer, an HTTP error, or not a pipeline answer.
            StatementError: The server refused the batch itself.
        """
        if self.client is None:
            raise IndexBackendUnavailableError(LIBSQL_BACKEND, "not open")
        try:
            response = await self.client.post("/v2/pipeline", json=body)
        except (httpx2.HTTPError, RuntimeError) as error:
            # Its text may hold the URL: only the kind is told.
            raise IndexBackendUnavailableError(LIBSQL_BACKEND, type(error).__name__) from None
        if response.is_error:
            raise IndexBackendUnavailableError(LIBSQL_BACKEND, f"HTTP {response.status_code}")
        try:
            first = response.json()["results"][0]
            ok = first["type"] == "ok"
            found = first["response"]["result"] if ok else first["error"]["message"]
        except (ValueError, KeyError, TypeError, IndexError) as error:
            reason = f"the answer is not a pipeline result ({type(error).__name__})"
            raise IndexBackendUnavailableError(LIBSQL_BACKEND, reason) from None
        if not ok:
            raise StatementError(str(found))
        return found
