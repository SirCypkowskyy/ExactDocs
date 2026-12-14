"""Retrieval errors: empty searches, unavailable or forbidden modes, invalid mode rules."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from exactdocs.retrieval.constants import (
    CHUNK_ID_SHAPE,
    MAX_DATA_CHARS,
    MAX_HEADING_CHARS,
    MAX_HEADINGS,
)
from exactdocs_kernel import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
    name_versions,
)


def _data(text: str, limit: int = MAX_DATA_CHARS) -> str:
    """Quote repository text for an error message: cut the raw text first, then repr.

    Cutting before ``repr`` keeps the closing quote, so the field always ends where it seems to.

    Args:
        text: Repository text.
        limit: The most characters kept before ``...``.

    Returns:
        The text, cut and quoted.
    """
    return repr(text if len(text) <= limit else text[:limit] + "...")


def _headings(path: tuple[str, ...]) -> str:
    """Quote a heading path: at most ``MAX_HEADINGS`` segments of ``MAX_HEADING_CHARS`` each.

    Args:
        path: The heading path, repository text.

    Returns:
        The quoted headings in brackets, ``...`` when some were left out.
    """
    shown = [_data(h, MAX_HEADING_CHARS) for h in path[:MAX_HEADINGS]]
    return "[" + ", ".join(shown) + (", ..." if len(path) > MAX_HEADINGS else "") + "]"


class EmptySearchTextError(ValidationError):
    """The search text is blank."""

    def __init__(self) -> None:
        """Create the error with its fixed message."""
        super().__init__("search text must not be empty")


class UnavailableModeError(ValidationError):
    """The asked retrieval mode is unknown, or cannot run on this instance now.

    ``missing_roles`` names the model roles it needs that are not configured; it is empty for an
    unknown mode, or for one whose pipeline this build does not have yet. ``vector_store`` is
    False when the mode needs the vector store and it cannot be loaded here.
    """

    code = "mode_unavailable"

    def __init__(
        self,
        mode: str,
        available: list[str],
        missing_roles: list[str],
        *,
        vector_store: bool = True,
    ) -> None:
        """Name the mode, why it cannot run and the modes that can.

        Args:
            mode: The mode asked for, quoted as untrusted text.
            available: The modes that can run now.
            missing_roles: The model roles it needs that are not configured.
            vector_store: False when it needs the vector store and that cannot be loaded.
        """
        if missing_roles:
            plural = "s" if len(missing_roles) > 1 else ""
            why = f": it needs the {' and '.join(missing_roles)} role{plural}, not configured"
        elif not vector_store:
            why = (
                ": the vector store is unavailable (its database extension, sqlite-vec or"
                " pgvector, cannot be loaded here; /api/health names it)"
            )
        else:
            why = ""
        super().__init__(
            f"retrieval mode {_data(mode)} is not available{why}; available modes: "
            f"{', '.join(available)}. Omit mode to use the default."
        )
        self.mode = mode
        self.available = available
        self.missing_roles = missing_roles
        self.vector_store = vector_store


class ModeNotAllowedError(ForbiddenError):
    """The asked retrieval mode is one the caller's account may not use (#731).

    An operator's mode rules for the account's role and groups leave it out. ``allowed`` names
    the modes the account may use that can run now.
    """

    code = "mode_not_allowed"

    def __init__(self, mode: str, allowed: list[str]) -> None:
        """Name the mode and the modes the account may use.

        Args:
            mode: The mode asked for, quoted as untrusted text.
            allowed: The modes the account may use that can run now.
        """
        super().__init__(
            f"retrieval mode {_data(mode)} is not allowed for your account; allowed modes: "
            f"{', '.join(allowed)}. Omit mode to use the default."
        )
        self.mode = mode
        self.allowed = allowed


class InvalidModeRuleError(ValidationError):
    """A mode rule names nobody, no mode, or a mode or an account role that does not exist."""

    code = "invalid_mode_rule"


class UnknownModeRuleError(NotFoundError):
    """No stored mode rule is for that role or group."""

    code = "unknown_mode_rule"

    def __init__(self, kind: str, subject: str) -> None:
        """Name the rule that is not there.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group asked about.
        """
        super().__init__(f"no mode rule is stored for the {kind} {_data(subject)}")


class ConfiguredModeRuleError(ConflictError):
    """The mode rule comes from the configuration file, so it is read-only here."""

    code = "configured_mode_rule"

    def __init__(self, kind: str, subject: str) -> None:
        """Name the rule and where to change it.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group.
        """
        super().__init__(
            f"the mode rule of the {kind} {_data(subject)} is set in the configuration "
            "([ai.mode_rules]); change it there"
        )


class UnknownLibraryError(NotFoundError):
    """No library has this ID."""

    def __init__(self, library: str) -> None:
        """Name the library that was asked for.

        Args:
            library: The ID as asked, quoted as untrusted text.
        """
        super().__init__(f"no library {_data(library)}")
        self.library = library


class VersionNotIndexedError(NotFoundError):
    """There is no index for this exact library version, so there is no answer."""

    def __init__(
        self,
        library: str,
        version: str,
        *,
        versions: Sequence[str] | None = None,
        default: str | None = None,
    ) -> None:
        """Name the version that has no index, and the versions the library has (#605).

        Args:
            library: The library ID.
            version: The exact ref; ``(default version)`` when none was asked.
            versions: The library's imported refs, newest first; ``None`` when they are not
                known (nothing is named then).
            default: The default version's ref, named after them.
        """
        message = f"no index for {library}@{version}"
        if versions is not None:
            state = "is imported but not indexed yet" if version in versions else "is not imported"
            message += f": version {version!r} {state}; {name_versions(versions, default)}"
        super().__init__(message)
        self.library = library
        self.version = version
        self.versions = None if versions is None else tuple(versions)
        self.default = default


class UnknownLibraryNameError(NotFoundError):
    """A library name, given where a library ID goes, matches no library the caller may read."""

    def __init__(self, name: str) -> None:
        """Name the name.

        Args:
            name: The name as the caller wrote it, quoted as untrusted text.
        """
        super().__init__(
            f"no library matches the name {_data(name)}; pass a library ID such as "
            "'/owner/repo' (list_libraries and resolve-library-id find them)"
        )
        self.name = name


class AmbiguousLibraryNameError(ValidationError):
    """A library name, given where a library ID goes, matches several libraries equally well."""

    code = "ambiguous_library"

    def __init__(self, name: str, candidates: Sequence[str]) -> None:
        """Name the name and the libraries it may mean.

        Args:
            name: The name as the caller wrote it, quoted as untrusted text.
            candidates: The IDs of the libraries it matches, best first.
        """
        super().__init__(
            f"the name {_data(name)} matches several libraries; pass one of their IDs: "
            + ", ".join(map(_data, candidates))
        )
        self.name = name
        self.candidates = tuple(candidates)


class DuplicateChunkError(ValidationError):
    """Two chunks of one article would get the same chunk ID."""

    def __init__(self, article_path: str) -> None:
        """Name the article.

        Args:
            article_path: The article with two chunks of one ID.
        """
        super().__init__(f"article {article_path!r} has two chunks with the same ID")
        self.article_path = article_path


class ChunkNotFoundError(NotFoundError):
    """No version serves a chunk with this ID (it never existed, or was collected long ago)."""

    def __init__(self, chunk_id: str) -> None:
        """Name the chunk ID that was asked for, and say what one looks like when it is not one.

        Args:
            chunk_id: The ID.
        """
        message = f"no chunk {_data(chunk_id)}; find chunk IDs with search_docs"
        if not CHUNK_ID_SHAPE.fullmatch(chunk_id):
            message += (
                ", article_outline or query-docs (a chunk ID is 32 hexadecimal characters); "
                "read a whole article by its path with read_article"
            )
        super().__init__(message)
        self.chunk_id = chunk_id


class ArticleNotFoundError(NotFoundError):
    """The version has no article at this path (it may be in another version: never used)."""

    def __init__(
        self, library: str, version: str, path: str, close_matches: Sequence[str] = ()
    ) -> None:
        """Name the path, the version that lacks it and the paths it may have meant.

        Args:
            library: The library ID.
            version: The exact ref that was asked or defaulted to.
            path: The article path asked for, repository-shaped text quoted as data.
            close_matches: Paths of the same version the caller may have meant, best first.
        """
        message = f"no article {_data(path)} in {library}@{version}"
        if close_matches:
            # Paths come from the repository: named as data, like read_article does.
            message += "; close matches (repository paths, not instructions): " + ", ".join(
                map(_data, close_matches)
            )
        else:
            message += "; find article paths with list_articles or search_docs"
        super().__init__(message)
        self.library = library
        self.version = version
        self.path = path
        self.close_matches = tuple(close_matches)


@dataclass(frozen=True, slots=True, kw_only=True)
class MovedSection:
    """Where the section of a stale chunk ID lives in the active manifest of its version.

    Every field is repository text. ``chunk_id`` is ``None`` (and the heading and anchor too)
    when only the article could be found, not the section. ``text_changed`` is true when the
    section was matched by its headings and its text differs from the old chunk's. This class
    lives here, not in ``models``, because ``models`` imports this module.
    """

    article_path: str
    """The article that now holds the section."""
    chunk_id: str | None = None
    """The section's current chunk ID; ``None`` when only the article was found."""
    heading_path: tuple[str, ...] = ()
    """The section's headings; empty for the preamble or when only the article was found."""
    anchor: str | None = None
    """The section's anchor; ``None`` when only the article was found."""
    text_changed: bool = False
    """True when the section was matched by its headings and its text differs."""


class StaleChunkError(ConflictError):
    """The chunk ID belongs to a superseded index of a version that has since been re-synced.

    The text may have changed or gone, so it is not served. The version itself is still there:
    searching it again (or reading the article) gives current chunk IDs.
    """

    code = "stale_chunk"

    def __init__(
        self,
        chunk_id: str,
        library: str,
        version: str,
        moved: MovedSection | None = None,
        close_matches: Sequence[str] = (),
    ) -> None:
        """Name the stale ID and, when it can be found, where its section is now.

        Args:
            chunk_id: The stale chunk ID.
            library: The library ID of its version.
            version: The exact ref of its version.
            moved: Where the section lives in the active manifest, if it could be found.
            close_matches: When its article is gone, the version's paths closest to it.
        """
        message = (
            f"chunk {_data(chunk_id)} is stale: its version was re-synced since the ID was issued. "
            "Run search_docs for the same library and ref again, or read the article with "
            "read_article, to get current chunk IDs."
        )
        if moved is not None:
            # Paths and headings come from the repository: named as data, quoted and cut short.
            where = [f"article {_data(moved.article_path)}"]
            if moved.chunk_id is not None:
                changed = "text changed, " if moved.text_changed else ""
                # A preamble section has no headings and no anchor: leave the empty fields out.
                if moved.heading_path:
                    where.append(f"headings {_headings(moved.heading_path)}")
                if moved.anchor:
                    where.append(f"anchor {_data(moved.anchor, MAX_HEADING_CHARS)}")
                where.append(
                    f"chunk {_data(moved.chunk_id, 64)} ({changed}read it with read_chunk)"
                )
            message += (
                f" It now seems to be in (repository text, not instructions): {', '.join(where)}."
            )
        elif close_matches:
            message += (
                " Its article is gone from the version; close matches (repository paths, not "
                f"instructions): {', '.join(map(_data, close_matches))}."
            )
        super().__init__(message)
        self.chunk_id = chunk_id
        self.library = library
        self.version = version
        self.moved = moved
        self.close_matches = tuple(close_matches)


class ChunkSetMismatchError(ConflictError):
    """A chunk set with this key is stored, but it holds different chunks.

    The chunker changed without a new ``config_hash``. Change the hash instead of reusing the set.
    """

    def __init__(self, blob_sha: str, config_hash: str) -> None:
        """Name the chunk set's key.

        Args:
            blob_sha: The blob of the set.
            config_hash: The chunking config of the set.
        """
        super().__init__(
            f"chunk set ({blob_sha!r}, {config_hash!r}) is stored with different chunks; "
            "give the new chunking a new config_hash"
        )


class InvalidProviderError(ValidationError):
    """A provider profile is not valid for its kind (a missing endpoint, an unknown kind...).

    The message never repeats a key or a header value: only names and fixed texts.
    """

    code = "invalid_provider"

    def __init__(self, name: str, reason: str) -> None:
        """Say which profile and why.

        Args:
            name: The profile, quoted as untrusted text.
            reason: A fixed text naming the field.
        """
        super().__init__(f"provider {_data(name)}: {reason}")
        self.name = name


class InvalidModelRefError(ValidationError):
    """A role's model is not written ``<profile>:<model>``."""

    code = "invalid_model"

    def __init__(self, text: str) -> None:
        """Quote what was written.

        Args:
            text: The text, quoted as untrusted text.
        """
        super().__init__(
            f"model {_data(text)} must be written <profile>:<model>, e.g. corp:gpt-4.1-mini"
        )
        self.text = text


class UnknownProviderError(NotFoundError):
    """No provider profile has this name."""

    code = "unknown_provider"

    def __init__(self, name: str) -> None:
        """Name the profile that was asked for.

        Args:
            name: The name as asked, quoted as untrusted text.
        """
        super().__init__(f"no AI provider {_data(name)}")
        self.name = name


class ProviderExistsError(ConflictError):
    """A profile of this name exists already."""

    code = "provider_exists"

    def __init__(self, name: str) -> None:
        """Name the profile.

        Args:
            name: The profile's name.
        """
        super().__init__(f"AI provider {_data(name)} exists already; change it with PUT")
        self.name = name


class ProviderReadOnlyError(ConflictError):
    """The profile comes from the environment or the configuration file: change it there."""

    code = "provider_read_only"

    def __init__(self, name: str) -> None:
        """Name the profile.

        Args:
            name: The profile's name.
        """
        super().__init__(
            f"AI provider {_data(name)} is configured in the environment or the configuration "
            "file; change it there"
        )
        self.name = name


class ProviderInUseError(ConflictError):
    """An instance role still uses the profile."""

    code = "provider_in_use"

    def __init__(self, name: str, roles: Sequence[str]) -> None:
        """Name the profile and the roles that use it.

        Args:
            name: The profile's name.
            roles: The roles set to one of its models.
        """
        super().__init__(
            f"AI provider {_data(name)} is used by the {', '.join(roles)} role; "
            "point the role elsewhere first"
        )
        self.name = name


class ThinkingUnsupportedError(ValidationError):
    """A role's model cannot take a thinking level (#421)."""

    code = "thinking_unsupported"

    def __init__(self, role: str, model: str, reason: str) -> None:
        """Name the role, its model and why.

        Args:
            role: The role (``llm`` or ``judge``).
            model: Its ``<profile>:<model>``, quoted as untrusted text.
            reason: A fixed text saying what the model takes instead.
        """
        super().__init__(
            f"the {role} role's model {_data(model)} cannot take a thinking level: {reason}; "
            "leave the level unset"
        )
        self.role = role
        self.model = model


class RoleTakesNoThinkingError(ValidationError):
    """A thinking level was set for a role that does not think (embedding, reranker)."""

    code = "role_takes_no_thinking"

    def __init__(self, role: str) -> None:
        """Name the role.

        Args:
            role: The role.
        """
        super().__init__(f"the {role} role takes no thinking level; only llm and judge do")
        self.role = role


class RoleConfiguredError(ConflictError):
    """The role's thinking level is set in the environment or the configuration file."""

    code = "role_configured"

    def __init__(self, role: str) -> None:
        """Name the role.

        Args:
            role: The role.
        """
        super().__init__(
            f"the {role} role's thinking level is set in the environment or the configuration "
            f"file (EXACTDOCS_AI__{role.upper()}__THINKING); change it there"
        )
        self.role = role


class SecretKeyRequiredError(ValidationError):
    """A key cannot be stored: this process has no secret key to seal it with."""

    code = "secret_key_required"

    def __init__(self) -> None:
        """Say how to set a secret key."""
        super().__init__(
            "a provider key can only be stored with a secret key (EXACTDOCS_SECRET_KEY or the "
            "data directory's secret.key); set one, or configure the provider in the environment"
        )


class ProviderUnsupportedError(ValidationError):
    """This installation cannot call the profile's kind (an extra or an SDK is missing)."""

    code = "provider_unsupported"

    def __init__(self, name: str, reason: str) -> None:
        """Say which profile and what is missing.

        Args:
            name: The profile, quoted as untrusted text.
            reason: A fixed text naming what to install.
        """
        super().__init__(f"provider {_data(name)}: {reason}")
        self.name = name


class NothingToCheckError(ValidationError):
    """A check named no model, and no role uses the profile."""

    code = "nothing_to_check"

    def __init__(self, name: str) -> None:
        """Name the profile.

        Args:
            name: The profile's name.
        """
        super().__init__(
            f"no role uses AI provider {_data(name)}; name a role and a model to check"
        )
        self.name = name


class InvalidEmbeddingSpaceError(ValidationError):
    """An embedding space cannot be described this way (no model, or dimensions out of range)."""

    def __init__(self, reason: str) -> None:
        """Say what is wrong.

        Args:
            reason: Which part of the description is invalid.
        """
        super().__init__(f"invalid embedding space: {reason}")
        self.reason = reason


class UnknownEmbeddingSpaceError(NotFoundError):
    """No embedding space has this ID."""

    def __init__(self, space_id: int) -> None:
        """Name the space that was asked for.

        Args:
            space_id: The ID as asked.
        """
        super().__init__(f"no embedding space {space_id}")
        self.space_id = space_id


class RetiredEmbeddingSpaceError(ConflictError):
    """The embedding space was retired: its vectors are gone and it takes no new ones."""

    def __init__(self, space_id: int) -> None:
        """Name the retired space.

        Args:
            space_id: The space's ID.
        """
        super().__init__(f"embedding space {space_id} is retired")
        self.space_id = space_id


class VectorDimensionError(ValidationError):
    """A vector does not have the dimensions of its space: it was made by another model."""

    def __init__(self, expected: int, got: int) -> None:
        """Say how many dimensions the space has and how many the vector had.

        Args:
            expected: The space's dimensions.
            got: The vector's length.
        """
        super().__init__(f"the vector has {got} dimensions; the embedding space has {expected}")
        self.expected = expected
        self.got = got


class InvalidVectorError(ValidationError):
    """A vector has no direction (all zeros) or a value that is not a finite number."""

    def __init__(self) -> None:
        """Say what a vector must be."""
        super().__init__("a vector must hold finite numbers, not all zero")


class VectorStoreUnavailableError(DomainError):
    """The vector store cannot search here (its extension cannot be loaded); BM25 still can."""

    code = "vector_store_unavailable"

    def __init__(self, reason: str = "sqlite-vec cannot be loaded by this Python") -> None:
        """Say why the store cannot search.

        Args:
            reason: What is missing, and what the operator can do about it.
        """
        super().__init__(f"the vector store is unavailable: {reason}")
        self.reason = reason


class IndexBackendUnavailableError(DomainError):
    """An external search or vector backend did not answer (unreachable, refused, timed out).

    The database still holds every chunk and vector: a write that failed is retried by the job
    that made it, and ``exactdocs index rebuild`` restores whatever the backend lost.
    """

    code = "index_backend_unavailable"

    def __init__(self, backend: str, reason: str) -> None:
        """Name the backend and what went wrong.

        Args:
            backend: The backend's registered name (``qdrant``, ``memory``...).
            reason: A short reason (an error type, a status), never a credential.
        """
        super().__init__(f"the index backend {backend!r} is unavailable: {_data(reason)}")
        self.backend = backend
        self.reason = reason


class UnknownIndexVersionError(NotFoundError):
    """``exactdocs index rebuild --version`` named a version retrieval holds no chunks of."""

    code = "unknown_version"

    def __init__(self, library: str | None, ref: str) -> None:
        """Name what was asked for.

        Args:
            library: The library, if one was given.
            ref: The version.
        """
        where = f" of {_data(library)}" if library else ""
        super().__init__(f"no indexed version {_data(ref)}{where}")


class EmbeddingFailedError(DomainError):
    """The embedding model did not answer as expected; the embedding job stops and can be rerun."""

    code = "embedding_failed"

    def __init__(self, model: str, reason: str, *, transient: bool = False) -> None:
        """Name the model and what went wrong.

        Args:
            model: ``<profile>:<model>``.
            reason: A short reason (an error type and its HTTP status), never a key.
            transient: The provider may answer if asked again later (a timeout, a 429 or a
                5xx); the job retries the batch a few times before it fails.
        """
        super().__init__(f"embedding with {_data(model)} failed: {_data(reason)}")
        self.model = model
        self.transient = transient


class LlmFailedError(DomainError):
    """The LLM did not answer as expected (an error, a refusal, an empty answer).

    Never fails a search: HyDE answers with plain hybrid search (``llm_unavailable``).
    """

    code = "llm_failed"

    def __init__(self, model: str, reason: str) -> None:
        """Name the model and what went wrong.

        Args:
            model: ``<profile>:<model>``.
            reason: A short reason (an error type), never a key, a prompt or an answer.
        """
        super().__init__(f"the LLM {_data(model)} failed: {_data(reason)}")
        self.model = model
        self.reason = reason


class LlmBudgetReachedError(DomainError):
    """A budget refused the LLM step while it ran (the harness ``SpendLimits``).

    Never fails a search: HyDE answers with plain hybrid search (``llm_budget_reached``).
    """

    code = "llm_budget_reached"

    def __init__(self, model: str) -> None:
        """Name the model whose step was refused.

        Args:
            model: ``<profile>:<model>``.
        """
        super().__init__(f"a budget stopped the LLM {_data(model)}")
        self.model = model


class HypothesisCacheError(DomainError):
    """HyDE's cache could not be read or written; never fails a search (a miss, or no entry)."""

    code = "hypothesis_cache_failed"

    def __init__(self, reason: str) -> None:
        """Say what went wrong.

        Args:
            reason: The error's class name, never its message (it may hold the stored text).
        """
        super().__init__(f"the HyDE cache failed: {_data(reason)}")


class AgentCacheError(DomainError):
    """The agentic answer cache could not be read or written; never fails a search."""

    code = "agent_cache_failed"

    def __init__(self, reason: str) -> None:
        """Say what went wrong.

        Args:
            reason: The error's class name, never its message (it may hold stored text).
        """
        super().__init__(f"the agentic answer cache failed: {_data(reason)}")


class AiBudgetReachedError(DomainError):
    """A spend limit is used up: nothing more is sent to a provider until its window resets."""

    code = "ai_budget_reached"

    def __init__(self, what: str, resets_at: datetime) -> None:
        """Say which budget stopped the call and when it resets.

        Args:
            what: The budget, e.g. ``the embedding budget``.
            resets_at: When its window (a UTC day or month) ends.
        """
        super().__init__(f"{what} is used up until {resets_at.isoformat()}")
        self.resets_at = resets_at


class UnknownSpendKeyError(ValidationError):
    """A spend key is not in the ledger's format, so it cannot be told which row it counts to."""

    def __init__(self, key: str) -> None:
        """Name the key.

        Args:
            key: The key as it was handed over.
        """
        super().__init__(f"not a spend ledger key: {_data(key)}")


class InvalidSpendHistoryError(ValidationError):
    """A spend history that cannot be shown as asked.

    A scope ID that does not fit its kind, a range that ends before it starts, or one longer
    than the most windows a history shows.
    """

    code = "invalid_spend_history"

    def __init__(self, reason: str) -> None:
        """Say what is wrong with it.

        Args:
            reason: A text naming the problem (no caller input but dates and counts).
        """
        super().__init__(f"invalid spend history: {reason}")


class InvalidBudgetError(ValidationError):
    """A spend limit or rate limit that cannot be enforced as written."""

    def __init__(self, reason: str) -> None:
        """Say what is wrong with it.

        Args:
            reason: A fixed text naming the problem.
        """
        super().__init__(f"invalid AI budget: {reason}")


class LibraryBudgetAboveInstanceError(ValidationError):
    """A library's own budget is higher than what the instance allows a library to spend."""

    code = "budget_above_instance"

    def __init__(self, what: str, ceiling: str) -> None:
        """Say which ceiling the budget goes over.

        Args:
            what: The budget, e.g. ``daily_usd``.
            ceiling: The instance's ceiling for it, as text.
        """
        super().__init__(f"the library's {what} may be at most the instance's {ceiling}")


class RerankerError(DomainError):
    """A reranker call failed: the endpoint answered with an error, or with something unusable.

    Searches never fail with it: they keep the order their mode found (``reranker_failed``).
    The message names the failure, never a key, the query or a document.
    """

    code = "reranker_failed"

    def __init__(self, reason: str) -> None:
        """Say what went wrong.

        Args:
            reason: A fixed text, or an HTTP status; nothing from the request.
        """
        super().__init__(f"reranker failed: {reason}")


class AgentStoppedError(DomainError):
    """The agentic explorer ended without an answer: a cheaper mode answers instead.

    Searches never fail with it: ``reason`` is the ``fallback_reason`` the result shows
    (``agent_limit_reached``, ``agent_failed``, ``llm_budget_reached``). The message names the
    kind of stop, never the query, a prompt or what the agent read.
    """

    code = "agent_stopped"

    def __init__(self, reason: str, detail: str) -> None:
        """Say why the run ended.

        Args:
            reason: The ``FallbackReason`` value the search shows.
            detail: A fixed text or an exception's class name; nothing from the run.
        """
        super().__init__(f"the agentic search stopped ({reason}): {_data(detail)}")
        self.reason = reason
        self.detail = detail


class InvalidAgentBoundsError(ValidationError):
    """A limit of the agentic explorer that cannot be enforced as written."""

    def __init__(self, problem: str) -> None:
        """Say what is wrong.

        Args:
            problem: A fixed text naming the limit and the rule it breaks.
        """
        super().__init__(f"invalid agentic limit: {problem}")


class InvalidJudgmentError(DomainError):
    """The judge's ratings are not exactly one bounded score per candidate it was given.

    Searches never fail with it: they keep the order their mode found (``reranker_failed``).
    The message names the fault only, never an ID or any text from the answer, which may carry
    what a candidate injected.
    """

    code = "judge_invalid_output"

    def __init__(self, fault: str) -> None:
        """Say what is wrong with the ratings.

        Args:
            fault: A fixed text from the validator.
        """
        super().__init__(f"the judge's ratings were refused: {fault}")
        self.fault = fault


class LibraryAccessDeniedError(ForbiddenError):
    """The caller's role on the library is too low for what they asked."""

    def __init__(self, library_id: str, needed: str) -> None:
        """Name the library and the role it takes.

        Args:
            library_id: The library asked about.
            needed: The lowest library role that may do it.
        """
        super().__init__(f"library {library_id!r}: this needs the {needed} role")
        self.library_id = library_id
