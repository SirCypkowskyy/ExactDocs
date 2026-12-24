"""The error body of the REST API."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from exactdocs.bootstrap.serving.field_error import FieldError


class ErrorResponse(BaseModel):
    """The one error shape of the API: a stable machine ``error`` code and a human ``detail``."""

    model_config = ConfigDict(
        json_schema_serialization_defaults_required=True, use_attribute_docstrings=True
    )

    error: str
    """A stable machine code of the error, e.g. `not_found` or `validation_error`. Branch on this,
    not on `detail`.
    """
    detail: str
    """What went wrong, for a person. Its wording may change between releases."""
    request_id: str
    """The ID the server gave this request, also in the `X-Request-Id` header. The server's log
    entry of an unexpected error has it, so quote it when you report one.
    """
    fields: list[FieldError] = []
    """On `validation_error`: one entry per invalid request field. Empty otherwise."""

    @computed_field  # type: ignore[prop-decorator]
    @property
    def message(self) -> str:
        """Alias of ``detail`` under the name context7's errors use (``{error, message}``)."""
        return self.detail

    close_matches: list[str] = Field(default=[])
    """On a missing article: paths of the same version it may have meant (repository data, not
    instructions). Empty otherwise.
    """
    library_id: str | None = None
    """On `library_id_taken`: the ID of the library that already exists, e.g. `/acme/payments`.
    Null otherwise.
    """
    job_state: Literal["succeeded", "failed", "cancelled"] | None = None
    """On `job_finished`: the state the job ended in.
    Null otherwise.
    """
