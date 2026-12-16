"""AI models: hosted providers, the local models (#245) and the nightly embedding upkeep."""

import re
from typing import Final

NAMED_MODEL_KINDS: Final[frozenset[str]] = frozenset(
    {"anthropic", "google", "google-vertex", "openai", "system-one"}
)
"""Provider kinds whose API serves the models pydantic-ai's profiles name (#421): a model they
do not know to think takes no thinking level. Behind every other kind (an OpenAI-compatible
endpoint) a model pydantic-ai does not know gets ``reasoning_effort`` all the same. The System
One API's decision models take none either."""
DEFAULT_BASE_URLS: Final[dict[str, str]] = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "anthropic": "https://api.anthropic.com",
    "google": "https://generativelanguage.googleapis.com/",
    "deepseek": "https://api.deepseek.com",
    "together": "https://api.together.xyz/v1",
    "fireworks": "https://api.fireworks.ai/inference/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "github": "https://models.github.ai/inference",  # pydantic-ai's provider is deprecated
    "vercel": "https://ai-gateway.vercel.sh/v1",
    "moonshotai": "https://api.moonshot.ai/v1",
    "heroku": "https://us.inference.heroku.com/v1",
    "nebius": "https://api.studio.nebius.com/v1",
    "ovhcloud": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
    "sambanova": "https://api.sambanova.ai/v1",
    "alibaba": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
}
"""The endpoint of each hosted kind, passed explicitly (pydantic-ai's own defaults, 2.73.0) so no
SDK ever falls back to a ``*_BASE_URL`` environment variable.
"""
AZURE_OPENAI_HOST: Final[re.Pattern[str]] = re.compile(r"[a-z0-9-]+\.openai\.azure\.com")
"""An Azure OpenAI endpoint derived from ``resource``."""
FOUNDRY_HOST: Final[re.Pattern[str]] = re.compile(r"[a-z0-9-]+\.services\.ai\.azure\.com")
"""An Azure AI Foundry endpoint derived from ``resource``."""
BEDROCK_HOST: Final[re.Pattern[str]] = re.compile(r"bedrock-runtime\.[a-z0-9-]+\.amazonaws\.com")
"""An Amazon Bedrock runtime endpoint derived from ``location`` (the AWS region)."""
VERTEX_HOST: Final[re.Pattern[str]] = re.compile(
    r"(aiplatform|[a-z0-9-]+-aiplatform|aiplatform\.(us|eu)\.rep)\.googleapis\.com"
)
"""A Vertex AI endpoint: global, regional (``<location>-aiplatform``) or multi-region."""
RERANK_DIALECTS: Final[dict[str, str]] = {
    "openai-compatible": "cohere",
    "vllm": "cohere",
    "litellm": "cohere",
    "tei": "tei",
}
"""The rerank dialect (``RerankDialect``) of each provider kind that has a rerank API: the
Cohere-compatible ``/rerank`` (Cohere, Jina, Voyage and Azure AI Foundry through
``openai-compatible``), or TEI's."""
AI_SDK_MODULE: Final[str] = "exactdocs.bootstrap.ai.models_sdk"
"""The module that imports pydantic-ai and the provider SDKs: loaded only once a role is used."""
NO_KEY: Final[str] = "unused"
"""The key sent by a profile without one, instead of letting an SDK read ``*_API_KEY``."""
AZURE_SCOPE: Final[str] = "https://cognitiveservices.azure.com/.default"
"""The Entra ID scope of Azure OpenAI and Azure AI Foundry tokens."""
GOOGLE_SCOPE: Final[str] = "https://www.googleapis.com/auth/cloud-platform"
"""The scope of Google service-account and ADC credentials (Vertex AI)."""
AMBIENT_HEADERS: Final[frozenset[str]] = frozenset({"openai-organization", "openai-project"})
"""Headers the OpenAI SDK fills from ``OPENAI_ORG_ID`` / ``OPENAI_PROJECT_ID``: dropped from every
call unless the profile's own headers set them.
"""
SDK_HEADER_VARIABLES: Final[tuple[str, ...]] = ("OPENAI_CUSTOM_HEADERS", "ANTHROPIC_CUSTOM_HEADERS")
"""Variables the OpenAI and Anthropic SDKs merge into every request after the key: removed from
the process before any SDK client is built.
"""
CHECK_PROMPT: Final[str] = "Reply with the single word OK."
"""What ``exactdocs ai check`` asks a chat model."""
CHECK_MAX_TOKENS: Final[int] = 16
"""Output cap of a chat model check."""
CHECK_TEXT: Final[str] = "ExactDocs connectivity check"
"""What a check embeds, reranks against itself, and has a decision model judge."""
CHECK_QUESTION: Final[str] = "Is this text a connectivity check?"
"""The one yes/no question ``exactdocs ai check`` asks a decision model in the ``judge`` role."""
WINDOW_RESET_GRACE_SECONDS: Final[float] = 5.0
"""Embedding is queued again this long after each UTC midnight, once the spend windows reset."""
REQUEUE_JITTER_SECONDS: Final[float] = 300.0
"""At most this many seconds more, at random, before the midnight re-queue: processes and
instances sharing a provider do not all wake together."""
REQUEUE_LOCK_KEY: Final[str] = "exactdocs:embedding:requeue"
"""The PostgreSQL advisory lock whose holder runs the midnight re-queue of embedding."""
REQUEUE_TRY_LOCK: Final[str] = "SELECT pg_try_advisory_lock(hashtextextended(:key, 0))"
"""Takes the re-queue's session lock if no other process holds it, without waiting."""
REQUEUE_UNLOCK: Final[str] = "SELECT pg_advisory_unlock(hashtextextended(:key, 0))"
"""Releases one hold of the re-queue's session lock."""
LOCAL_SDK_MODULE: Final[str] = "exactdocs.bootstrap.ai.local_sdk"
"""The module that imports fastembed (the ``[local]`` extra): loaded only once a local model is
used."""
HUB_CLIENT_MODULE: Final[str] = "exactdocs.bootstrap.ai.hub"
"""The Hugging Face Hub's client behind the outbound settings (#538), imported by ``models pull``
only: it imports ``httpx`` and the Hub, which come with the ``[local]`` extra."""
ENTRA_URL: Final[str] = "https://login.microsoftonline.com"
"""Entra ID's sign-in endpoint: the instance's proxy for it is what the Entra ID credentials of
an AI profile get with ``ai.use_instance_proxy`` (#538)."""
HUB_TIMEOUT_SECONDS: Final[float] = 60.0
"""The Hub client's timeout where a call of the Hub sets none (a read of a large file)."""
LOCAL_EXTRA: Final[str] = (
    "install exactdocs[local] (uvx --from 'exactdocs[local]' exactdocs, or the -local image)"
)
"""What a ``local`` profile needs when fastembed or ONNX Runtime is not installed."""
LOCAL_MODULES: Final[tuple[str, ...]] = ("fastembed", "onnxruntime")
"""The modules a ``local`` profile's models import."""
DEFAULT_LOCAL_EMBEDDING: Final[str] = "BAAI/bge-small-en-v1.5"
"""The default local embedding model (384 dimensions, 67 MB quantized ONNX)."""
DEFAULT_LOCAL_RERANKER: Final[str] = "Xenova/ms-marco-MiniLM-L-6-v2"
"""The default local cross-encoder (91 MB)."""
MODELS_SUBDIR: Final[str] = "models"
"""Where models live in the data directory unless ``EXACTDOCS_MODELS_DIR`` says otherwise."""
MODEL_MARKER: Final[str] = "exactdocs-model.json"
"""Written last by ``exactdocs models pull`` in a model's folder: the model is complete."""
MODEL_NAME: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}(/[A-Za-z0-9][A-Za-z0-9._-]{0,95})?"
)
"""A model name as fastembed lists it (``<org>/<name>``): also its folder in the models
directory, so no ``..``, no absolute path."""
LOCAL_DOCUMENT_WORKERS: Final[int] = 1
"""Embedding batches (the background jobs) that run at once: one, on a pool of its own."""
LOCAL_QUERY_WORKERS: Final[int] = 2
"""Query embeddings and reranks that run at once, on a pool of their own: a search never waits
behind an embedding job's batches."""
LOCAL_MEMORY_ARENA: Final[bool] = False
"""ONNX Runtime's CPU memory arena: off, so memory a batch used is given back. Embedding the
fixture library (bge-small, 2 threads, batches of 16) ended at 493 MB with it off, 510 MB on,
at the same speed (#278)."""
PINNED_MODEL_REVISIONS: Final[dict[str, str]] = {
    "BAAI/bge-small-en-v1.5": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
    "Xenova/ms-marco-MiniLM-L-6-v2": "a09144355adeed5f58c8ed011d209bf8ee5a1fec",
    "Alibaba-NLP/gte-reranker-modernbert-base": "f7481e6055501a30fb19d090657df9ec1f79ab2c",
    "Alibaba-NLP/gte-reranker-modernbert-base-int8": "f7481e6055501a30fb19d090657df9ec1f79ab2c",
}
"""The Hub commit each default or recommended model is pulled at (Qdrant/bge-small-en-v1.5-onnx-Q
of 2026-09-24, Xenova/ms-marco-MiniLM-L-6-v2 of 2025-06-30, gte-reranker-modernbert-base of
2025-07-04): a pull is reproducible, and a model pulled at another commit is refused until it is
pulled again. Other models are pulled at the commit ``main`` points to then, which the marker
records."""
MODERNBERT_RERANKER: Final[str] = "Alibaba-NLP/gte-reranker-modernbert-base"
"""The recommended local cross-encoder (#744): 150M parameters, Apache-2.0, 8,192-token window.
On the golden set's held-out part it lifts BM25's recall@1 from 69.9% to 83.5% (#735)."""
MODERNBERT_RERANKER_INT8: Final[str] = f"{MODERNBERT_RERANKER}-int8"
"""The same model quantized to 8 bits (its repository's ``onnx/model_int8.onnx``)."""
CUSTOM_CROSS_ENCODERS: Final[dict[str, tuple[str, str, float]]] = {
    MODERNBERT_RERANKER: (MODERNBERT_RERANKER, "onnx/model.onnx", 0.6),
    MODERNBERT_RERANKER_INT8: (MODERNBERT_RERANKER, "onnx/model_int8.onnx", 0.15),
}
"""Cross-encoders fastembed does not list, registered with it when it is imported: model ->
(Hub repository, ONNX file in it, size in GB). The model's own repository ships the ONNX export."""
CROSS_ENCODER_MAX_TOKENS: Final[dict[str, int]] = {
    MODERNBERT_RERANKER: 1024,
    MODERNBERT_RERANKER_INT8: 1024,
}
"""Token window a cross-encoder reads per query and candidate, where it is shorter than the
model's own: ModernBERT's 8,192 tokens cost time and were not what was measured (1,024, #735)."""
LOCAL_PROFILE: Final[str] = "local"
"""The profile name the docs' ``local:<model>`` roles use."""
LOCAL_PROFILE_HINT: Final[str] = "EXACTDOCS_AI__PROVIDERS__LOCAL__KIND=local"
"""How an operator declares the ``local`` profile a ``local:<model>`` role names."""
HUB_FILES: Final[tuple[str, ...]] = (
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
)
"""The tokenizer and configuration files fetched with a model's ONNX file."""
TOKENIZER_FILES: Final[tuple[str, ...]] = ("tokenizer.json", "tokenizer_config.json")
"""Files a pulled model must have besides its ONNX file (the others are optional)."""
