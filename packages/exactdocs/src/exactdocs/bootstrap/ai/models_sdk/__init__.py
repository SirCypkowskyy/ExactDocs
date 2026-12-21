"""The pydantic-ai side of the ``ModelFactory`` (#241): loaded only once a model is called.

``models.PydanticAiModels`` imports this module the first time a configured role is used (a
check, an embedding, a chat turn), never at start: with nothing configured, nothing of the
``[ai]`` extra is imported (RUN-02).

Every SDK client is built with explicit values only: the endpoint, the key (``unused`` for a
profile without one), the project, location and credentials, the API version. No model is ever
built from a ``"<provider>:<model>"`` string, which would let pydantic-ai infer the provider and
the SDKs read ``OPENAI_API_KEY``, ``*_BASE_URL`` and the like from the environment. Every call
goes through the profile's own ``httpx2`` client: its proxy on the transport (the profile's
own, else the instance's outbound proxy when ``ai.use_instance_proxy`` is on; the environment's
proxy variables are never read by the client), the instance's CA bundle (#538), its extra
headers, one retry layer (the SDK's), an overall timeout, and a guard that refuses any host but
the profile's endpoint.
"""

from exactdocs.bootstrap.ai.models_sdk._access import (
    entra_chain,
    entra_token_provider,
    http_client,
    read_key,
)
from exactdocs.bootstrap.ai.models_sdk._builders import (
    bare_chat_model,
    chat_model,
    embedder,
    reranker,
)
from exactdocs.bootstrap.ai.models_sdk._checks import (
    call_errors,
    check_chat,
    check_embedding,
    check_rerank,
)
from exactdocs.bootstrap.ai.models_sdk._foreign_host import ForeignHostError
from exactdocs.bootstrap.ai.models_sdk._hosts import base_url
from exactdocs.bootstrap.ai.models_sdk._thinking import thinking_unsupported

__all__ = [
    "ForeignHostError",
    "bare_chat_model",
    "base_url",
    "call_errors",
    "chat_model",
    "check_chat",
    "check_embedding",
    "check_rerank",
    "embedder",
    "entra_chain",
    "entra_token_provider",
    "http_client",
    "read_key",
    "reranker",
    "thinking_unsupported",
]
