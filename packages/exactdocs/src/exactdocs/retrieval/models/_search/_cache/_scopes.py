"""What a cached agentic answer belongs to (#100)."""

import hashlib
import json
from dataclasses import dataclass, fields
from typing import Literal

from exactdocs.retrieval.constants._cache import AGENT_CACHE_FORMAT
from exactdocs.retrieval.models._index import TagFilter, TagMatch
from exactdocs.retrieval.models._providers import ModelRef
from exactdocs.retrieval.models._search._agent import AgentBounds
from exactdocs.retrieval.models._search._versions import SearchableVersion

AgentCacheAudience = Literal["library", "caller"]
"""Who shares cached agentic answers (``[ai.agentic_cache] scope``): ``library``, every caller of
a library's version, or ``caller``, each caller only their own."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentCacheScope:
    """What a cached agentic answer belongs to: everything that decides which chunks it may hold.

    An answer is reused only within its scope: the searched version's manifest (a re-sync is a
    new manifest, so a new scope), the ``llm`` model that found it, and a fingerprint of the
    search's tag filter, the agent's limits, the library's repo guidance, who shares it and the
    cache format. ``similarity`` names the space questions are compared in (the embedding
    model's, or ``bm25``): a new embedding model is a new scope, never a comparison across two
    models. ``library`` is kept to forget a library's
    answers when its settings change.
    """

    library: str
    """The library searched, case folded."""
    manifest_id: str
    """The searched version's manifest."""
    model: str
    """The ``llm`` role's ``<profile>:<model>``."""
    fingerprint: str
    """SHA-256 (hex) of the tag filter, the agent's limits, ``similarity`` and the format."""
    similarity: str
    """``bm25``, or the embedding model's identity (``<kind>:<model>:<dimensions>:<format>``)."""

    @classmethod
    def of(
        cls,
        *,
        version: SearchableVersion,
        model: ModelRef,
        tag_filter: TagFilter,
        bounds: AgentBounds,
        similarity: str,
        audience: str = "",
        repo_guidance: str = "off",
    ) -> AgentCacheScope:
        """Build the scope of an agentic search.

        Args:
            version: The version searched.
            model: The ``llm`` role's model.
            tag_filter: The search's tag filter.
            bounds: The agent's limits.
            similarity: The space questions are compared in.
            audience: Who shares its answers: empty for every caller of the library, else
                ``caller_audience`` of the caller.
            repo_guidance: The library's ``RepoGuidance`` (#101): what the agent was told by
                the manifest's instruction files (the files themselves belong to the manifest).

        Returns:
            The scope.
        """
        tags = sorted(set(tag_filter.tags))
        settled = {
            "format": AGENT_CACHE_FORMAT,
            "tags": tags,
            "match": tag_filter.match.value if tags else TagMatch.ANY.value,
            "bounds": {f.name: getattr(bounds, f.name) for f in fields(bounds)},
            "similarity": similarity,
            "audience": audience,
            "repo_guidance": repo_guidance,
        }
        digest = hashlib.sha256(json.dumps(settled, sort_keys=True).encode()).hexdigest()
        return cls(
            library=version.library.casefold(),
            manifest_id=version.manifest_id,
            model=str(model),
            fingerprint=digest,
            similarity=similarity,
        )
