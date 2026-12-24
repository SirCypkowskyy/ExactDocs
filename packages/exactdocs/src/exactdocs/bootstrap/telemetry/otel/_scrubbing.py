"""What is taken out of a span before it is exported."""

from urllib.parse import parse_qsl, urlencode

from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.trace import Status

from exactdocs.bootstrap.telemetry.constants import (
    GEN_AI_PREFIX,
    MESSAGES_SUFFIX,
    PROMPT_SPAN_ATTRIBUTES,
    QUERY_TEXT_PARAMETERS,
    REDACTED,
    SCRUBBED_EXCEPTION_ATTRIBUTES,
    SCRUBBED_SPAN_ATTRIBUTES,
    URL_QUERY_ATTRIBUTE,
)


def redact_query(query: str) -> str:
    """Replace the values of the query-text parameters of a URL query string.

    Args:
        query: The URL's query string, without the ``?``.

    Returns:
        The same parameters, in order, with ``REDACTED`` for each query-text value.
    """
    return urlencode(
        [
            (name, REDACTED if name in QUERY_TEXT_PARAMETERS else value)
            for name, value in parse_qsl(query, keep_blank_values=True)
        ]
    )


def is_prompt(key: str) -> bool:
    """Say whether a span attribute holds what a model was sent or answered.

    Args:
        key: The attribute's name.

    Returns:
        True for ``PROMPT_SPAN_ATTRIBUTES`` and any other ``gen_ai.*.messages`` attribute.
    """
    return key in PROMPT_SPAN_ATTRIBUTES or (
        key.startswith(GEN_AI_PREFIX) and key.endswith(MESSAGES_SUFFIX)
    )


def scrub(span: ReadableSpan) -> ReadableSpan:
    """Return the span without query text: redacted ``url.query``, no exception text, no caller.

    The exception's type stays (``exception.type`` and the span's error status); its message and
    stack trace go: a validation error quotes the value it refused, e.g. the query. FastMCP's
    ``enduser.id`` and ``enduser.scope`` (who called) go as well.

    Args:
        span: A finished span.

    Returns:
        A copy of it, scrubbed.
    """
    attributes = {
        key: value
        for key, value in (span.attributes or {}).items()
        if key not in SCRUBBED_SPAN_ATTRIBUTES and not is_prompt(key)
    }
    query = attributes.get(URL_QUERY_ATTRIBUTE)
    if isinstance(query, str):
        attributes[URL_QUERY_ATTRIBUTE] = redact_query(query)
    events = [
        Event(
            event.name,
            {
                key: value
                for key, value in (event.attributes or {}).items()
                if key not in SCRUBBED_EXCEPTION_ATTRIBUTES
            },
            event.timestamp,
        )
        for event in span.events
    ]
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=attributes,
        events=events,
        links=span.links,
        kind=span.kind,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


def without_prompts(span: ReadableSpan) -> ReadableSpan:
    """Return the span without what a model was sent or answered (``PROMPT_SPAN_ATTRIBUTES``).

    What the query-text opt-in keeps: it never turns prompts on.

    Args:
        span: A finished span.

    Returns:
        The span itself when it has none of them, else a copy without them.
    """
    attributes = span.attributes or {}
    if not any(is_prompt(key) for key in attributes):
        return span
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes={k: v for k, v in attributes.items() if not is_prompt(k)},
        events=span.events,
        links=span.links,
        kind=span.kind,
        status=span.status,
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )
