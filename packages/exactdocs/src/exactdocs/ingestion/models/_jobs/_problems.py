"""A problem a job lists with a file, and the codes of such problems."""

from dataclasses import dataclass
from enum import StrEnum


class ProblemCode(StrEnum):
    """Why a file shows up in a job's problems; stable, clients may branch on it."""

    BINARY = "binary"
    TOO_LARGE = "too_large"
    UNDECODABLE = "undecodable"
    NOT_A_FILE = "not_a_file"
    UNREADABLE = "unreadable"
    BAD_FILE_NAME = "bad_file_name"
    UNPARSABLE = "unparsable"
    """The file was read but could not be parsed or cut into chunks; the rest was imported."""
    FRONT_MATTER = "front_matter"
    """The article was imported, but its front matter is malformed or partly ignored."""
    NOT_AN_IMAGE = "not_an_image"
    """A referenced image is not a PNG, JPEG, GIF, WebP or SVG by its content."""
    IMAGE_BUDGET = "image_budget"
    """An image was left out because the version's images already use their count or byte budget."""
    MISSING_IMAGE = "missing_image"
    """An article references an image that the repository does not have at this commit."""
    TRUNCATED = "truncated"
    """The marker that says more files were skipped than ``MAX_JOB_PROBLEMS``."""
    CONTEXT7 = "context7"
    """The root ``context7.json`` cannot be used and was ignored; the import went on without it."""
    INSTRUCTION_FILES = "instruction_files"
    """The instruction files (repo guidance) could not be read; the version has none."""
    MARKUP = "markup"
    """The article was imported, but some of its markup was not converted: an unknown
    reStructuredText directive or role (kept as text), an include (reStructuredText, AsciiDoc)
    that could not be read, or a Markdown include left unexpanded."""

    @property
    def is_skip(self) -> bool:
        """Whether the file was left out of the version (as opposed to imported with a note)."""
        return self not in {
            ProblemCode.FRONT_MATTER,
            ProblemCode.MARKUP,
            ProblemCode.TRUNCATED,
            ProblemCode.CONTEXT7,
            ProblemCode.INSTRUCTION_FILES,
        }

    @property
    def is_article_note(self) -> bool:
        """Whether it is a per-article note, listed up to ``MAX_JOB_NOTES`` apart from skips."""
        return self in {ProblemCode.FRONT_MATTER, ProblemCode.MARKUP}


@dataclass(frozen=True, slots=True, kw_only=True)
class FileProblem:
    """A problem with one file of an import: ``code`` is the stable kind, ``reason`` the text."""

    path: str
    """The file's repository path; empty for the ``truncated`` marker."""
    code: ProblemCode
    """What kind of problem it is."""
    reason: str
    """What happened, in words for users."""
