"""Compare two answers whose bodies must be the same but for the ID of each request."""

import httpx

from exactdocs.bootstrap.serving.constants import REQUEST_ID_HEADER


def same_but_for_id(response: httpx.Response) -> str:
    """Return the body without its request ID, which is random and so tells a caller nothing."""
    return response.text.replace(response.headers[REQUEST_ID_HEADER], "")
