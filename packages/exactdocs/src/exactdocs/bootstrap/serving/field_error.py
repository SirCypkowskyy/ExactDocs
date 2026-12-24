"""One invalid field in a REST error."""

from pydantic import BaseModel, ConfigDict


class FieldError(BaseModel):
    """One invalid request field."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    loc: list[str | int]
    """Where the field is: its location (`body`, `query`, `path`, `header` or `cookie`), then its
    name, then the keys or list indexes into it, e.g. `["body", "tag_rules", 0, "pattern"]`.
    """
    msg: str
    """What is wrong with it, for a person."""
    type: str
    """A stable machine code of the problem, e.g. `missing` or `string_too_long`."""
