"""What an import takes from a repository's README: its title, description and logos."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadmeSummary:
    """What a root README says about its library; ``None`` where it says nothing usable."""

    title: str | None = None
    """The first H1's text (or its image's ``alt``), else the ``alt`` of a logo opening the file."""
    description: str | None = None
    """The first paragraph's text after where the title was found."""
    logos: tuple[str, ...] = ()
    """The ``src`` of each image at the top of the README whose path or ``alt`` says "logo", in
    order (#504); ``logo_candidates`` turns them into repository paths."""
