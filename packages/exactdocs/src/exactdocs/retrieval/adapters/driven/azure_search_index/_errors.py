"""Why Azure AI Search did not answer, never with a credential."""

import json
from collections.abc import Collection

from azure.core.exceptions import (
    AzureError,
    ClientAuthenticationError,
    HttpResponseError,
    ServiceRequestError,
    ServiceResponseError,
)


def short_message(text: str, hidden: Collection[str]) -> str:
    """Return a message on one line, cut at 200 characters, without any secret.

    Args:
        text: The message.
        hidden: The secrets (the API key) never to repeat.

    Returns:
        The message.
    """
    line = " ".join(text.split())
    for secret in hidden:
        line = line.replace(secret, "***")
    return line[:200]


def server_message(error: HttpResponseError) -> str:
    """Return what the service said about a refused request.

    Args:
        error: The error.

    Returns:
        The service's own message when it gave one, else the HTTP reason.
    """
    response = error.response
    try:
        body = json.loads(response.text()) if response is not None else {}
    except ValueError, TypeError:
        body = {}
    message = (body.get("error") or {}).get("message") if isinstance(body, dict) else None
    return str(message or error.reason or type(error).__name__)


def failure_reason(error: AzureError, hidden: Collection[str]) -> str:
    """Say briefly why Azure AI Search did not answer, never with a credential.

    Args:
        error: What the client raised.
        hidden: The secrets never to repeat.

    Returns:
        The kind of failure, with the service's own message for a refused request.
    """
    status = getattr(error, "status_code", None)
    if status in {401, 403}:
        return (
            f"authentication failed (HTTP {status}): check the API key, or the Entra ID "
            "identity's roles on the service (Search Service Contributor and Search Index Data "
            "Contributor)"
        )
    if isinstance(error, ClientAuthenticationError):
        return f"no Entra ID token ({short_message(str(error), hidden)})"
    if isinstance(error, HttpResponseError) and status is not None:
        return f"HTTP {status}: {short_message(server_message(error), hidden)}"
    if isinstance(error, ServiceResponseError):
        return f"the answer was cut or timed out ({type(error).__name__})"
    if isinstance(error, ServiceRequestError):
        return f"no answer ({short_message(str(error), hidden)})"
    return f"{type(error).__name__}: {short_message(str(error), hidden)}"
