"""An account's own default mode, read and set."""

from pydantic import ConfigDict, Field, field_validator

from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.dtos._settings._modes import ModeStatusOut
from exactdocs.retrieval.models import FallbackReason, RetrievalMode
from exactdocs_kernel import MAX_NAME


class GetAccountRetrievalQuery(Dto):
    """Whose own default mode to read."""

    account: str = Field(max_length=MAX_NAME)
    """The account's ID: the caller's."""


class SetAccountRetrievalCommand(Dto):
    """Set (or clear, with no ``mode``) the mode an account's own searches use by default."""

    account: str = Field(max_length=MAX_NAME)
    """The account's ID: the caller's."""
    mode: str | None = Field(default=None, max_length=MAX_NAME)
    """`bm25`, `vector`, `hybrid`, `hybrid_hyde` or `agentic`: one the account may use and that
    can run now. Empty: no default of its own."""

    @field_validator("mode", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        """Treat a blank mode as none.

        Args:
            value: The raw mode.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value


class AccountRetrievalOut(Dto):
    """An account's own default mode, and what its searches may use (#731)."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    mode: RetrievalMode | None
    """The default the account chose for its own searches, in the web UI and through its tokens;
    null: none, so the library's mode applies, else the instance's."""
    instance_mode: RetrievalMode | None
    """The instance's setting (`EXACTDOCS_AI__MODE`); null: the best mode configured."""
    effective_mode: RetrievalMode
    """The mode its searches without `mode` run in now, on a library with no mode of its own."""
    fallback_reason: FallbackReason | None = Field(default=None)
    """Set when its own or the instance's mode was skipped: it cannot run now
    (`mode_unavailable`, `vector_store_unavailable`) or the account may no longer use it
    (`mode_not_allowed`)."""
    limited: bool
    """A mode rule of its role or of one of its groups limits the account; false: it may use
    every mode."""
    modes: list[ModeStatusOut]
    """Every mode: whether it can run now and whether this account may use it."""
