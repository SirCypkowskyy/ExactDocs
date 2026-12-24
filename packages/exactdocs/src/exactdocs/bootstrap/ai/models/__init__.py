"""Implements retrieval's ``ModelFactory`` port with pydantic-ai, imported only when called.

This module is light: it imports no SDK. ``unsupported`` says, from the installed packages alone,
whether a profile can be called here; the first call loads ``models_sdk`` (pydantic-ai, the
OpenAI, Anthropic and Google SDKs, azure-identity). Keys are produced at each call: a sealed
one is opened with the secret box (its own HKDF purpose), an ``api_key_file`` is read again (so a
rotated secret counts), an environment key is held here and nowhere else. Each profile has one
``httpx2`` client, rebuilt (and the old one closed) when the profile changes.

- ``_configured``: the configured AI, read from the settings, and the factory of every profile kind.
- ``_budgets``: the spend limits, read from the settings.
- ``_remote``: the profiles behind an endpoint.
- ``_endpoints``: the SDK side, loaded once, and one endpoint per profile.
- ``_packages``: what a profile's calls need installed.
- ``_embeddings``: the embedding models of both kinds of embedder.
"""

from exactdocs.bootstrap.ai.models._budgets import budgets
from exactdocs.bootstrap.ai.models._configured import AiModels, ConfiguredAi, configured_ai
from exactdocs.bootstrap.ai.models._embeddings import AiEmbeddingModels
from exactdocs.bootstrap.ai.models._remote import PydanticAiModels

__all__ = [
    "AiEmbeddingModels",
    "AiModels",
    "ConfiguredAi",
    "PydanticAiModels",
    "budgets",
    "configured_ai",
]
