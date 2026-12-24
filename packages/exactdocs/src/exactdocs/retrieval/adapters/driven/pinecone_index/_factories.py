"""The options, and the factory ``INDEX_BACKENDS`` names for the ``pinecone`` backend."""

import math
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from exactdocs.retrieval.adapters.driven.pinecone_index._hybrid import PineconeHybridVectorBackend
from exactdocs.retrieval.adapters.driven.pinecone_index._options import PineconeOptions
from exactdocs.retrieval.adapters.driven.pinecone_index._vectors import PineconeVectorBackend
from exactdocs.retrieval.constants._vector_databases import (
    PINECONE_FALSE,
    PINECONE_HYBRID_ALPHA,
    PINECONE_MAX_NAMESPACE,
    PINECONE_NAMESPACE,
    PINECONE_OPTIONS,
    PINECONE_TIMEOUT_SECONDS,
    PINECONE_TRUE,
)
from exactdocs_kernel import OutboundNetwork


def _text(options: Mapping[str, object], key: str) -> str | None:
    """Read a text option; blank counts as unset.

    Args:
        options: The options.
        key: The option.

    Returns:
        The trimmed text, or ``None``.

    Raises:
        TypeError: It is not text.
    """
    value = options.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        message = f"{key} must be text"
        raise TypeError(message)
    return value.strip() or None


def _flag(options: Mapping[str, object], key: str) -> bool:
    """Read a yes/no option (``true``/``false`` from the environment too); unset is no.

    Args:
        options: The options.
        key: The option.

    Returns:
        The flag.

    Raises:
        ValueError: It is neither.
    """
    value = options.get(key)
    if value is None or isinstance(value, bool):
        return bool(value)
    text = str(value).strip().lower()
    if text in PINECONE_TRUE | PINECONE_FALSE:
        return text in PINECONE_TRUE
    message = f"{key} must be true or false"
    raise ValueError(message)


def _number(options: Mapping[str, object], key: str, default: float) -> float:
    """Read a number option (text from the environment too).

    Args:
        options: The options.
        key: The option.
        default: Its value when unset.

    Returns:
        The number.

    Raises:
        ValueError: It is not a finite number.
    """
    value = options.get(key)
    if value is None:
        return default
    number = math.nan
    if isinstance(value, int | float | str) and not isinstance(value, bool):
        try:
            number = float(value)
        except ValueError:
            number = math.nan
    if not math.isfinite(number):
        message = f"{key} must be a number"
        raise ValueError(message)
    return number


def pinecone_options(options: Mapping[str, object]) -> PineconeOptions:
    """Check the ``[index_backends.pinecone]`` options.

    Args:
        options: ``host`` or ``index``; ``api_key`` (environment) or ``api_key_file``;
            optionally ``namespace``, ``hybrid``, ``hybrid_alpha`` and ``timeout``.

    Returns:
        The options.

    Raises:
        ValueError: An option is unknown, missing, or out of range.
    """
    unknown = sorted(set(options) - PINECONE_OPTIONS)
    if unknown:
        message = (
            f"unknown option(s) {', '.join(unknown)} (known: {', '.join(sorted(PINECONE_OPTIONS))})"
        )
        raise ValueError(message)
    host, index = _text(options, "host"), _text(options, "index")
    if (host is None) == (index is None):
        message = "set one of host (the index's host) and index (its name)"
        raise ValueError(message)
    api_key, key_file = _text(options, "api_key"), _text(options, "api_key_file")
    if api_key is not None and key_file is not None:
        message = "set api_key or api_key_file, not both"
        raise ValueError(message)
    if key_file is not None:
        try:
            api_key = Path(key_file).expanduser().read_text("utf-8").strip() or None
        except OSError as error:
            message = f"api_key_file {key_file!r} cannot be read ({type(error).__name__})"
            raise ValueError(message) from error
    if api_key is None:
        message = (
            "set api_key (EXACTDOCS_INDEX_BACKENDS__PINECONE__API_KEY) or api_key_file; "
            "Pinecone Local takes any key"
        )
        raise ValueError(message)
    namespace = _text(options, "namespace") or PINECONE_NAMESPACE
    if (
        not namespace.isascii()
        or not namespace.isprintable()
        or len(namespace) > PINECONE_MAX_NAMESPACE
    ):
        message = f"namespace must be printable ASCII, at most {PINECONE_MAX_NAMESPACE} characters"
        raise ValueError(message)
    alpha = _number(options, "hybrid_alpha", PINECONE_HYBRID_ALPHA)
    if not 0 <= alpha <= 1:
        message = "hybrid_alpha must be between 0 and 1"
        raise ValueError(message)
    timeout = _number(options, "timeout", PINECONE_TIMEOUT_SECONDS)
    if timeout <= 0:
        message = "timeout must be a positive number of seconds"
        raise ValueError(message)
    return PineconeOptions(
        host=host,
        index=index,
        api_key=api_key,
        namespace=namespace,
        hybrid=_flag(options, "hybrid"),
        hybrid_alpha=alpha,
        timeout=timeout,
    )


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> PineconeVectorBackend:
    """Build the vector backend from its ``[index_backends.pinecone]`` options (no request yet).

    Args:
        options: The options (see ``pinecone_options``).
        network: The outbound proxy, NO_PROXY and CA bundle (#538): the SDK's ``proxy_url`` and
            ``ssl_ca_certs``; none: direct, the system's trust.

    Returns:
        The backend; one that answers hybrid searches itself when ``hybrid`` is set.
    """
    checked = replace(pinecone_options(options), network=network or OutboundNetwork())
    if checked.hybrid:
        return PineconeHybridVectorBackend(options=checked)
    return PineconeVectorBackend(options=checked)
