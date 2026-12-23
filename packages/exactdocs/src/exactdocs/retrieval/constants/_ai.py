"""AI providers (#241) and the models retrieval calls: profiles, HTTP rerankers, local models."""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

PROFILE_NAME_PATTERN: Final[str] = r"^[a-z0-9][a-z0-9_-]{0,62}$"
"""``PROFILE_NAME`` for request validation."""
PROFILE_NAME: Final[re.Pattern[str]] = re.compile(PROFILE_NAME_PATTERN)
"""A provider profile's name: lower case (environment variable names fold case), digits, ``_``
and ``-``; it is the ``<profile>`` of a role's ``<profile>:<model>``.
"""
_EXCLUDED_KINDS: Final[frozenset[str]] = frozenset(
    {"bedrock", "groq", "mistral", "cohere", "xai", "huggingface"}
)
"""Provider kinds pydantic-ai has whose SDK ``exactdocs[ai]`` does not include."""
_SELF_HOSTED_KINDS: Final[frozenset[str]] = frozenset(
    {"openai-compatible", "ollama", "vllm", "litellm", "azure", "tei", "system-one"}
)
"""Provider kinds with no endpoint of their own: a profile must give ``base_url``."""
_HOSTED_KINDS: Final[frozenset[str]] = frozenset({
    "openai", "openrouter", "google", "deepseek", "together", "fireworks", "cerebras", "github",
    "vercel", "moonshotai", "heroku", "nebius", "ovhcloud", "sambanova", "alibaba",
})  # fmt: skip
"""Hosted provider kinds: every call needs a key."""
_OPTIONAL_KIND_FIELDS: Final[tuple[str, ...]] = (
    "api_version", "project", "location", "credentials_file", "adc", "platform", "auth", "resource",
)  # fmt: skip
"""Profile fields that apply to some kinds only."""
_KIND_FIELDS: Final[dict[str, frozenset[str]]] = {
    "azure": frozenset({"api_version", "auth", "resource"}),
    "google-vertex": frozenset({"project", "location", "credentials_file", "adc"}),
    "anthropic/api": frozenset({"platform"}),
    "anthropic/vertex": frozenset({"platform", "project", "location", "credentials_file", "adc"}),
    "anthropic/foundry": frozenset({"platform", "resource", "auth"}),
    "anthropic/bedrock": frozenset({"platform", "location"}),
}
"""Which of ``_OPTIONAL_KIND_FIELDS`` a kind (an Anthropic platform: ``anthropic/<platform>``)
may set; any other kind sets none.
"""
DNS_LABEL: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", re.IGNORECASE)
"""One DNS label: ``resource``, ``location`` and ``project`` become part of an endpoint's host or
path, so nothing that could end the host (``.``, ``/``, ``?``, ``#``, ``@``, ``%``) gets in.
"""
MAX_MODEL_NAME: Final[int] = 200
"""Longest model name a role or a check may name."""
MAX_MODEL_REF: Final[int] = 264
"""Longest ``<profile>:<model>``."""
MAX_URL: Final[int] = 2048
"""Longest base URL or proxy URL of a profile."""
MAX_KEY: Final[int] = 16384
"""Longest provider key the REST API stores."""
HEADER_NAME: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,100}")
"""An HTTP header name (an RFC 9110 token) of a profile's extra headers."""
CREDENTIAL_HEADERS: Final[frozenset[str]] = frozenset({
    "authorization", "proxy-authorization", "cookie", "x-api-key", "api-key", "apikey",
})  # fmt: skip
"""Extra header names refused (lower case): they carry a credential, which belongs in the key."""
CREDENTIAL_HEADER_SUFFIXES: Final[tuple[str, ...]] = ("-key", "-token", "-secret", "-password")
"""Extra header name endings refused for the same reason (``X-Portkey-Api-Key``, ...)."""
MAX_HEADERS: Final[int] = 20
"""Most extra headers a profile may send."""
MAX_HEADER_VALUE: Final[int] = 4096
"""Longest value of one extra header."""
MAX_REQUEST_TIMEOUT: Final[float] = 600.0
"""Longest overall timeout of one model call, in seconds."""
MAX_RETRIES: Final[int] = 10
"""Most retries of one model call (the SDK's own, the one retry layer)."""
MAX_RERANK_DOCUMENT_CHARS: Final[int] = 8000
"""Longest candidate text sent to a reranker (about 2000 tokens); a longer chunk is cut at the
end. Every supported endpoint truncates further to its model's window itself (Cohere's
``max_tokens_per_doc``, TEI's ``truncate``)."""
MAX_RERANK_QUERY_CHARS: Final[int] = 2000
"""Longest query text sent to a reranker."""
COHERE_RERANK_BATCH: Final[int] = 100
"""Most documents in one Cohere-compatible ``/rerank`` request (Cohere, Jina and Voyage take up to
1000; gateways may take fewer)."""
TEI_RERANK_BATCH: Final[int] = 32
"""Most texts in one TEI ``/rerank`` request: TEI's default ``--max-client-batch-size``."""
DEFAULT_REQUEST_TIMEOUT: Final[float] = 60.0
"""Overall timeout of one model call when a profile sets none, in seconds."""
DEFAULT_RETRIES: Final[int] = 2
"""Retries of one model call when a profile sets none."""
MASK: Final[str] = "***"
"""What stands for a secret (a key, a header value, a proxy password) wherever one is shown."""
STORED_PROFILE_FIELDS: Final[tuple[str, ...]] = (
    "base_url", "key_file", "proxy", "request_timeout", "max_retries", "api_version", "project",
    "location", "credentials_file", "adc", "platform", "auth", "resource",
)  # fmt: skip
"""The ``ProviderProfile`` fields a stored profile keeps as JSON (beside name, kind and key)."""
MAX_CHECK_ERROR: Final[int] = 500
"""Longest error text a provider check reports."""
LOCAL_MODEL_ERRORS: Final[tuple[type[Exception], ...]] = (
    RuntimeError,
    ValueError,
    TypeError,
    OSError,
    MemoryError,
)
"""What a failing tokenizer or local model call raises; bootstrap adds ONNX Runtime's own errors
(``Fail``, ``InvalidArgument``... which derive from ``Exception`` only)."""
LOCAL_EMBEDDING_BATCH: Final[int] = 16
"""Most texts a local model embeds per call, whatever ``batch_size`` says: a batch pads every
text to its longest, and ONNX Runtime's working memory grows with it. Embedding the fixture
library with bge-small peaked at 636 MB in batches of 64 and 510 MB in batches of 16, and took
3.2 s instead of 4.3 s (#278)."""
_RETRIEVAL_INSTRUCTION: Final[str] = "Represent this sentence for searching relevant passages: "
"""The query instruction of the English bge, arctic-embed and mxbai model cards."""
LOCAL_QUERY_INSTRUCTIONS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "bge-small-en-v1-5": _RETRIEVAL_INSTRUCTION,
        "bge-base-en-v1-5": _RETRIEVAL_INSTRUCTION,
        "bge-large-en-v1-5": _RETRIEVAL_INSTRUCTION,
        "bge-small-en": _RETRIEVAL_INSTRUCTION,
        "bge-base-en": _RETRIEVAL_INSTRUCTION,
        "bge-small-zh-v1-5": "为这个句子生成表示以用于检索相关文章\N{FULLWIDTH COLON}",
        "snowflake-arctic-embed-xs": _RETRIEVAL_INSTRUCTION,
        "snowflake-arctic-embed-s": _RETRIEVAL_INSTRUCTION,
        "snowflake-arctic-embed-m": _RETRIEVAL_INSTRUCTION,
        "snowflake-arctic-embed-m-long": _RETRIEVAL_INSTRUCTION,
        "snowflake-arctic-embed-l": _RETRIEVAL_INSTRUCTION,
        "mxbai-embed-large-v1": _RETRIEVAL_INSTRUCTION,
    }
)
"""What a local embedding model's card puts in front of a query, by ``models.model_key``
(#745). fastembed 0.10.0's ``query_embed`` adds none for these models, and their cards put nothing
in front of a passage, so chunks are embedded as before. Models whose cards prefix passages too
(e5, nomic) are left out: their chunks would need embedding again."""
LOCAL_RERANK_TIMEOUT: Final[float] = 5.0
"""The reranker timeout when a search's reranker (the instance's, or a library's own) runs on a
``local`` profile and none is set: a CPU reranks 32 long candidates in about 0.2 to 2 s, more on
fewer cores."""
LOCAL_RERANK_BATCH: Final[int] = 8
"""Candidates a local cross-encoder scores per ONNX call: smaller batches pad less (on a 4-core CPU
32 candidates of 2,000 characters took 2.4 s in batches of 8, 3.5 s in one batch)."""
EMBEDDINGS_SDK_MODULE: Final[str] = "exactdocs.retrieval.adapters.driven.ai_embeddings_sdk"
"""The pydantic-ai side of the embedding adapter, imported once an embedding model is called."""
HYDE_SDK_MODULE: Final[str] = "exactdocs.retrieval.adapters.driven.ai_hyde_sdk"
"""The pydantic-ai side of the HyDE writer, imported once a hypothetical answer is written."""
JUDGE_SDK_MODULE: Final[str] = "exactdocs.retrieval.adapters.driven.ai_judge_sdk"
"""The pydantic-ai side of the judge, imported once a judge rates candidates."""
