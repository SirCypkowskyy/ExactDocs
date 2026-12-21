"""The root ``context7.json`` of a checkout as an import or a preview read it."""

from dataclasses import dataclass

from exactdocs.ingestion.models import Context7Config


@dataclass(frozen=True, slots=True, kw_only=True)
class Context7Read:
    """The root ``context7.json`` of a checkout: parsed, or why it is ignored, or neither."""

    config: Context7Config | None = None
    """The parsed file; ``None`` when there is none or it is ignored."""
    warning: str | None = None
    """Why the file is ignored; ``None`` when it is not."""

    def notes(self) -> tuple[str, ...]:
        """Why the file is ignored, or what was left out of it.

        Returns:
            The warning, else the parsed file's notes.
        """
        return (self.warning,) if self.warning else (self.config.notes if self.config else ())
