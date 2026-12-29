"""The root files an import reads whatever the selection says: the README and ``context7.json``."""

import logging
from pathlib import Path

from exactdocs.ingestion.constants import CONTEXT7_FILE, CONTEXT7_MAX_BYTES
from exactdocs.ingestion.errors import InvalidContext7Error
from exactdocs.ingestion.models import ReadmeSummary, parse_context7, time_limit
from exactdocs.ingestion.ports.driven import ReadmeParser
from exactdocs.ingestion.use_cases._imports._context7 import Context7Read
from exactdocs.ingestion.use_cases._imports._reading._files import read_plain
from exactdocs.ingestion.use_cases._imports._skips import Skip

log = logging.getLogger(__name__)
"""Logs a README or ``context7.json`` that could not be read; reading them never fails an import."""


def summarize_readme(folder: Path, limit: int, parser: ReadmeParser) -> ReadmeSummary:
    """Summarize the root README (``README.md``, else ``README.mdx``); nothing if there is none.

    It is read whatever the path selection says (the git gateway always fetches it) and is as
    untrusted as any article. A README that is a symlink, not a plain file, too big or not
    UTF-8 counts as absent (the first of the two names that exists decides). This never raises,
    whatever ``parser`` does: the summary is a nicety and must not fail an import whose articles
    are fine.

    Args:
        folder: The checkout's folder.
        limit: The most bytes the README may have.
        parser: Reads the README's text.

    Returns:
        Its title, description and logos; empty when there is none.
    """
    for name in ("README.md", "README.mdx"):
        try:
            data = read_plain(folder / name, limit)
            if isinstance(data, Skip):
                return ReadmeSummary()
            with time_limit():
                return parser.summarize(data.decode())
        except FileNotFoundError:
            continue
        except Exception:
            log.exception("could not summarize the README of a checkout")
            return ReadmeSummary()
    return ReadmeSummary()


def read_context7(folder: Path) -> Context7Read:
    """Read and parse the root ``context7.json``; nothing if there is none. Never raises.

    Like the README it is read whatever the selection says and is untrusted. A file that is
    not a plain file, too big or not a valid ``context7.json`` gives a warning and is ignored.

    Args:
        folder: The checkout's folder.

    Returns:
        The parsed file, or why it is ignored.
    """
    try:
        data = read_plain(folder / CONTEXT7_FILE, CONTEXT7_MAX_BYTES)
        if isinstance(data, Skip):
            return Context7Read(warning=str(InvalidContext7Error(data.reason)))
        return Context7Read(config=parse_context7(data))
    except FileNotFoundError:
        return Context7Read()
    except InvalidContext7Error as error:
        return Context7Read(warning=str(error))
    except Exception:
        log.exception("could not read the context7.json of a checkout")
        return Context7Read(warning=str(InvalidContext7Error("it could not be read")))
