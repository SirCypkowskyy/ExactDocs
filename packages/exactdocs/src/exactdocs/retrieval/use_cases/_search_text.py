"""The text of one search."""

from dataclasses import dataclass

from exactdocs.retrieval.errors import EmptySearchTextError


@dataclass(frozen=True, slots=True)  # conventions: allow-positional -- one-field value object
class SearchText:
    """What the agent is looking for: an identifier, an error code or a question."""

    value: str
    """The text as the agent wrote it."""

    def __post_init__(self) -> None:
        """Refuse blank text.

        Raises:
            EmptySearchTextError: The text is blank.
        """
        if not self.value.strip():
            raise EmptySearchTextError
