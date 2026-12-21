"""The README parser, pinned from the checkout's files to its ``ReadmeSummary``.

These are characterization tests (#887): they pinned what the importer took from a checkout's
root README before the parser moved behind the ``ReadmeParser`` port, odd results included. The
parser they pinned is gone (moved, not copied, into ``MarkdownReadmeParser``), so the expected
values here are the record of it: every case gives the same summary through the port's adapter,
called as the import calls it. A case that pins a result nobody wants says so in a comment:
change it in the PR that changes the behaviour, not in a move.

The text rules alone (which paragraph is the description, which heading is the title) are listed
in ``test_readme.py`` and the logo rules in ``test_logos.py``; here every case goes through the
files of a checkout, as an import reads them.
"""

import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path

import pytest

from exactdocs.ingestion.adapters.driven.readme import MarkdownReadmeParser
from exactdocs.ingestion.constants import (
    LOGO_FILES,
    MAX_README_LOGOS,
    README_DESCRIPTION_MAX,
    README_TITLE_MAX,
)
from exactdocs.ingestion.models import (
    ProposedId,
    ReadmeSummary,
    RepositoryHost,
    RepositoryUrl,
    logo_candidates,
)
from exactdocs.ingestion.use_cases import ImportVersionUseCase

type Parser = Callable[[Path, int], ReadmeSummary]
"""Summarize the root README of a checkout's folder, reading at most ``limit`` bytes of it."""

# The module that holds the import's README reading, wherever #885 cuts it to.
import_code = sys.modules[ImportVersionUseCase.__module__]

read_readme = vars(import_code)["summarize_readme"]
"""How an import reads the README: the file it picks, the limits, then the parser it is given."""

PARSERS = [pytest.param(partial(read_readme, parser=MarkdownReadmeParser()), id="port")]
"""The parsers compared with the recorded results: the port's adapter (#887)."""

LIMIT = 2048
"""The most bytes of the README read here (``EXACTDOCS_MAX_ARTICLE_BYTES`` in an import)."""

NONE = ReadmeSummary()
"""What a README that says nothing usable, or no README, gives."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Link:
    """A symbolic link to ``target``, which need not exist."""

    target: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Folder:
    """A directory, empty."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Fifo:
    """A named pipe: not a plain file, and reading it would block."""


type Entry = bytes | Link | Folder | Fifo


def write(folder: Path, files: Mapping[str, Entry]) -> Path:
    for name, entry in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        match entry:
            case bytes():
                path.write_bytes(entry)
            case Link(target=target):
                path.symlink_to(target)
            case Folder():
                path.mkdir()
            case Fifo():
                os.mkfifo(path)
    return folder


@pytest.fixture(params=PARSERS)
def parse(request: pytest.FixtureRequest, tmp_path: Path) -> Callable[..., ReadmeSummary]:
    parser: Parser = request.param

    def summarize(files: Mapping[str, Entry], limit: int = LIMIT) -> ReadmeSummary:
        return parser(write(tmp_path, files), limit)

    return summarize


def readme(text: str) -> dict[str, Entry]:
    return {"README.md": text.encode()}


# ---------------------------------------------------------------- which file is read

MD = b"# Md\n\nFrom the Markdown file.\n"
MDX = b"# Mdx\n\nFrom the MDX file.\n"
FROM_MD = ReadmeSummary(title="Md", description="From the Markdown file.")
FROM_MDX = ReadmeSummary(title="Mdx", description="From the MDX file.")


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        pytest.param({"README.md": MD}, FROM_MD, id="README.md"),
        pytest.param({"README.mdx": MDX}, FROM_MDX, id="README.mdx"),
        pytest.param({"README.md": MD, "README.mdx": MDX}, FROM_MD, id="README.md wins"),
        pytest.param({}, NONE, id="no README"),
        pytest.param({"README": MD}, NONE, id="no extension"),
        pytest.param({"README.markdown": MD}, NONE, id="README.markdown"),
        pytest.param({"README.rst": b"Rst\n===\n\nText.\n"}, NONE, id="README.rst"),
        pytest.param({"README.txt": MD}, NONE, id="README.txt"),
        pytest.param({"docs/README.md": MD}, NONE, id="not at the root"),
        pytest.param({".github/README.md": MD}, NONE, id="the GitHub folder"),
    ],
)
def test_the_root_readme_md_is_read_else_readme_mdx(
    parse: Callable[..., ReadmeSummary], files: Mapping[str, Entry], expected: ReadmeSummary
) -> None:
    assert parse(files) == expected


@pytest.mark.parametrize(
    "unusable",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b"\n \n", id="blank"),
        pytest.param(b"\xff\xfe not utf-8", id="not UTF-8"),
        pytest.param(b"x" * (LIMIT + 1), id="too big"),
        pytest.param(Link(target="other.md"), id="a link to a file"),
        pytest.param(Link(target="missing.md"), id="a dangling link"),
        pytest.param(Link(target="docs"), id="a link to a folder"),
        pytest.param(Folder(), id="a folder"),
        pytest.param(Fifo(), id="a named pipe"),
    ],
)
def test_a_readme_md_that_exists_decides_even_when_it_is_unusable(
    parse: Callable[..., ReadmeSummary], unusable: Entry
) -> None:
    files = {"other.md": MD, "docs/a.md": MD, "README.md": unusable, "README.mdx": MDX}

    assert parse(files) == NONE  # README.mdx is not read


@pytest.mark.parametrize(
    "unusable",
    [
        pytest.param(b"\xff\xfe not utf-8", id="not UTF-8"),
        pytest.param(b"x" * (LIMIT + 1), id="too big"),
        pytest.param(Link(target="other.md"), id="a link to a file"),
        pytest.param(Folder(), id="a folder"),
        pytest.param(Fifo(), id="a named pipe"),
    ],
)
def test_an_unusable_readme_mdx_says_nothing(
    parse: Callable[..., ReadmeSummary], unusable: Entry
) -> None:
    assert parse({"other.md": MD, "README.mdx": unusable}) == NONE


# ---------------------------------------------------------------- size and encoding


@pytest.mark.parametrize("limit", [16, README_DESCRIPTION_MAX])
def test_a_readme_of_exactly_the_limit_is_read_one_byte_more_is_not(
    parse: Callable[..., ReadmeSummary], limit: int
) -> None:
    head = b"# Md\n\n"
    exact = head + b"d" * (limit - len(head))

    assert parse({"README.md": exact}, limit) == ReadmeSummary(
        title="Md", description="d" * (limit - len(head))
    )
    assert parse({"README.md": exact + b"d"}, limit) == NONE


def test_the_title_and_description_are_cut_and_stripped_at_their_limits(
    parse: Callable[..., ReadmeSummary],
) -> None:
    title = "a" * (README_TITLE_MAX - 1) + " tail"
    description = "word " * README_DESCRIPTION_MAX

    summary = parse(readme(f"# {title}\n\n{description}\n"), 10 * LIMIT)

    assert summary.title == "a" * (README_TITLE_MAX - 1)  # the space at the cut is stripped
    assert summary.description == ("word " * (README_DESCRIPTION_MAX // 5)).rstrip()


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param("\ufeff# Acme\n\nText.\n".encode(), ("Acme", "Text."), id="a BOM"),
        pytest.param(b"# Acme\r\n\r\nText.\r\n", ("Acme", "Text."), id="CRLF"),
        pytest.param(b"# Ac\x00me\n\nTe\x00xt.\n", ("Acme", "Text."), id="NUL characters"),
        pytest.param("# Café\n\nÜber.\n".encode(), ("Café", "Über."), id="UTF-8"),
        pytest.param("# Café\n\nText.\n".encode("latin-1"), (None, None), id="Latin-1"),
        pytest.param("# Acme\n\nText.\n".encode("utf-16"), (None, None), id="UTF-16"),
    ],
)
def test_only_utf_8_is_read_and_invisible_characters_are_dropped(
    parse: Callable[..., ReadmeSummary], data: bytes, expected: tuple[str | None, str | None]
) -> None:
    summary = parse({"README.md": data})

    assert (summary.title, summary.description) == expected


# ---------------------------------------------------------------- title, description, badges


@pytest.mark.parametrize(
    ("text", "title", "description"),
    [
        ("# Acme\n\nA payments SDK.\n\n## Install\n\nRun it.\n", "Acme", "A payments SDK."),
        ("Acme\n====\n\nA payments SDK.\n", "Acme", "A payments SDK."),
        ('<h1 align="center">Acme</h1>\n\nA payments SDK.\n', "Acme", "A payments SDK."),
        ('<h1><img src="logo.svg" alt="Acme logo"></h1>\n\nText.\n', "Acme", "Text."),
        ("![Acme](assets/acme.png)\n\nA payments SDK.\n", "Acme", "A payments SDK."),
        ("# One\n\n# Two\n\nText.\n", "One", "Text."),
        ("Intro.\n\n# Acme\n\nAfter.\n", "Acme", "After."),
        ("## Install\n\nRun it.\n", None, "Run it."),
        ("Just a paragraph.\n", None, "Just a paragraph."),
        # Front matter is dropped; its title is an article's title, never a README's.
        ("---\ntitle: From front matter\n---\nText.\n", None, "Text."),
        ("# Acme\n\n- a list\n\n> a quote\n\n```\ncode\n```\n\nText.\n", "Acme", "Text."),
        ("# Acme\n\n| a | b |\n|---|---|\n| 1 | 2 |\n", "Acme", None),
        ("# Acme\n\n<p>An HTML paragraph.</p>\n\nText.\n", "Acme", "Text."),
        ("# Acme\n\n[Docs](https://x.y) | [API](https://x.z)\n\nText.\n", "Acme", "Text."),
        ("# Acme\n\nDocs: [https://x.y](https://x.y)\n\nText.\n", "Acme", "Text."),
        # Only a label at the start of a line makes a nav line: a second one mid-line does not.
        ("# Acme\n\nDocs: [a](x) · Source: [b](y)\n\nText.\n", "Acme", "Docs: a · Source: b"),
        ("# Acme <small>v2</small>\n\nText.\n", "Acme v2", "Text."),
    ],
)
def test_the_title_is_the_first_h1_and_the_description_the_first_paragraph_after_it(
    parse: Callable[..., ReadmeSummary], text: str, title: str | None, description: str | None
) -> None:
    summary = parse(readme(text))

    assert (summary.title, summary.description) == (title, description)


@pytest.mark.parametrize(
    ("text", "title", "description"),
    [
        (
            (
                "[![CI](https://github.com/a/b/actions/workflows/ci.yml/badge.svg)](x)\n"
                "[![PyPI](https://img.shields.io/pypi/v/acme.svg)](y)\n\n"
                "# Acme\n\nText.\n"
            ),
            "Acme",
            "Text.",
        ),
        (
            "# Acme [![CI](https://img.shields.io/badge/ci-passing-green)](x)\n\nText.\n",
            "Acme",
            "Text.",
        ),
        (
            "# Acme\n\n[![a](https://img.shields.io/a.svg)](x) ![b](b.svg)\n\nText.\n",
            "Acme",
            "Text.",
        ),
        ("![Acme](https://img.shields.io/badge/acme.svg)\n\nText.\n", None, "Text."),
        ('<img src="https://badge.fury.io/py/acme.svg" alt="Acme">\n\nText.\n', None, "Text."),
        (
            "[![a](https://img.shields.io/a.svg)](x) [![b](https://img.shields.io/b.svg)](y)\n",
            None,
            None,
        ),
    ],
)
def test_badges_are_never_the_title_nor_the_description(
    parse: Callable[..., ReadmeSummary], text: str, title: str | None, description: str | None
) -> None:
    summary = parse(readme(text))

    assert (summary.title, summary.description, summary.logos) == (title, description, ())


@pytest.mark.parametrize(
    ("name", "text", "title", "description"),
    [
        ("README.mdx", "import Foo from './foo'\n\n# Acme\n\nText.\n", "Acme", "Text."),
        ("README.mdx", "export const meta = {}\n\n# Acme\n\nText.\n", "Acme", "Text."),
        # Without a title, an MDX import line is the description (#887).
        ("README.mdx", "import Foo from './foo'\n\nText.\n", None, "import Foo from './foo'"),
        # A JSX component on one line is a paragraph: its text is the description (#887).
        ("README.mdx", "# Acme\n\n<Callout>Hi</Callout>\n\nText.\n", "Acme", "Hi"),
        ("README.mdx", "# Acme\n\n<Callout>\n\nText.\n\n</Callout>\n", "Acme", "Text."),
    ],
)
def test_mdx_is_read_as_plain_markdown(
    parse: Callable[..., ReadmeSummary],
    name: str,
    text: str,
    title: str | None,
    description: str | None,
) -> None:
    summary = parse({name: text.encode()})

    assert (summary.title, summary.description) == (title, description)


# ---------------------------------------------------------------- malformed input


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "---\ntitle: [unclosed\n---\n# Acme\n\nText.\n", ("Acme", "Text."), id="front matter"
        ),
        pytest.param("<h1>Acme\n\nText.\n", ("Acme", "Text."), id="an h1 left open"),
        pytest.param('<h1 <img src="x" alt="y"\n\nText.\n', (None, "Text."), id="a broken tag"),
        pytest.param("<![CDATA[x]]>\n\n# Acme\n\nText.\n", ("Acme", "Text."), id="CDATA"),
        pytest.param("<?php echo 1 ?>\n\n# Acme\n\nText.\n", ("Acme", "Text."), id="a PI"),
        pytest.param("<\n\n# Acme\n\nText.\n", ("Acme", "Text."), id="a lone <"),
        pytest.param(
            "<h1>&#99999999999;Acme</h1>\n\nText.\n",
            ("\ufffdAcme", "Text."),  # a character reference out of range is kept as U+FFFD
            id="a character reference out of range",
        ),
        pytest.param(">" * 1000 + " deep\n\nAfter.\n", (None, "After."), id="nested quotes"),
        pytest.param("<div>" * 5000 + "x\n", (None, None), id="nested HTML"),
        pytest.param("[" * 5000 + "x" + "]" * 5000, (None, "[" * 500), id="nested brackets"),
        pytest.param("*" * 5000 + "x", (None, "*" * 500), id="a run of emphasis"),
        pytest.param("<img " + "a=b " * 20000 + ">\n\n# Acme\n", ("Acme", None), id="attributes"),
    ],
)
def test_malformed_markup_gives_a_summary_and_never_raises(
    parse: Callable[..., ReadmeSummary], text: str, expected: tuple[str | None, str | None]
) -> None:
    summary = parse(readme(text), 10**6)

    assert (summary.title, summary.description) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("<h1><script>steal()</script>Acme</h1>\n\nText.\n", ("steal()Acme", "Text.")),
        ("<h1><style>p { }</style>Acme</h1>\n\nText.\n", ("p { }Acme", "Text.")),
        ("# Acme <script>x()</script>\n\nText.\n", ("Acme x()", "Text.")),
        ("# Acme\n\nA <script>x()</script> SDK.\n", ("Acme", "A x() SDK.")),
        ("<h1>Acme<!-- hidden --></h1>\n\nText.\n", ("Acme", "Text.")),
        ("<script>steal()</script>\n\n# Acme\n\nText.\n", ("Acme", "Text.")),
    ],
)
def test_script_and_style_text_inside_a_title_or_paragraph_is_kept(
    parse: Callable[..., ReadmeSummary], text: str, expected: tuple[str | None, str | None]
) -> None:
    """Pinned as it is, though unwanted (#887): it is text, never run, but it is no title."""
    summary = parse(readme(text))

    assert (summary.title, summary.description) == expected


class Exploding:
    """A README parser that raises on every README."""

    def summarize(self, source: str) -> ReadmeSummary:
        raise RecursionError(source)


def test_a_parser_that_raises_gives_an_empty_summary(tmp_path: Path) -> None:
    folder = write(tmp_path, readme("# Acme\n\nText.\n"))

    assert read_readme(folder, LIMIT, Exploding()) == NONE


# ---------------------------------------------------------------- logos

GITHUB = RepositoryUrl(
    url="https://github.com/Acme/Payments",
    host_kind=RepositoryHost.GITHUB,
    library_id=ProposedId("/acme/payments"),
)


def test_the_logos_are_the_images_at_the_top_that_say_logo_in_order(
    parse: Callable[..., ReadmeSummary],
) -> None:
    text = (
        '<p align="center"><img src="docs/acme-logo.svg" alt="Acme"></p>\n\n'
        '<h1><img src=".github/banner.png" alt="Acme logo"></h1>\n\n'
        "![logo](docs/acme-logo.svg)"  # seen already
        " ![Diagram](docs/flow.png)"  # says nothing of a logo
        " ![logo](https://img.shields.io/logo.svg)\n\n"  # a badge
        '<img src="  assets/logo.png  " alt="x">'  # spaces around the src are dropped
        ' <img src="   " alt="logo">\n\n'  # a blank src
        "![Acme logo](https://raw.githubusercontent.com/Acme/Payments/main/brand/logo.svg)\n\n"
        "Payments.\n\n"
        "## Install\n\n"
        "![logo](after-a-section.png)\n"
    )

    summary = parse(readme(text))

    assert summary == ReadmeSummary(
        title="Acme",
        description="Payments.",
        logos=(
            "docs/acme-logo.svg",
            ".github/banner.png",
            "assets/logo.png",
            "https://raw.githubusercontent.com/Acme/Payments/main/brand/logo.svg",
        ),
    )
    assert logo_candidates(summary.logos, GITHUB) == (
        "docs/acme-logo.svg",
        ".github/banner.png",
        "assets/logo.png",
        "brand/logo.svg",
        *(path for path in LOGO_FILES if path != "assets/logo.png"),
    )


def test_at_most_a_few_logos_are_kept_the_first_ones(
    parse: Callable[..., ReadmeSummary],
) -> None:
    images = "\n".join(f'<img src="brand/{n}-logo.svg">' for n in range(MAX_README_LOGOS + 2))

    summary = parse(readme(f"{images}\n\n# Acme\n"))

    assert summary.logos == tuple(f"brand/{n}-logo.svg" for n in range(MAX_README_LOGOS))
    assert logo_candidates(summary.logos, GITHUB)[:MAX_README_LOGOS] == summary.logos


@pytest.mark.parametrize(("paragraphs", "found"), [(65, True), (66, False)])
def test_only_the_first_tokens_of_a_readme_are_looked_through_for_a_logo(
    parse: Callable[..., ReadmeSummary], paragraphs: int, found: bool
) -> None:
    text = "# Acme\n\n" + "Text.\n\n" * paragraphs + "![logo](late-logo.png)\n"

    assert parse(readme(text)).logos == (("late-logo.png",) if found else ())


@pytest.mark.parametrize(("length", "found"), [(2048, True), (2049, False)])
def test_an_overlong_logo_source_is_no_logo(
    parse: Callable[..., ReadmeSummary], length: int, found: bool
) -> None:
    source = "a" * (length - len("-logo.png")) + "-logo.png"

    summary = parse(readme(f"![x]({source})\n\n# Acme\n"), 10 * LIMIT)

    assert summary.logos == ((source,) if found else ())


def test_markdown_inside_an_html_block_is_text_so_its_images_are_no_logos(
    parse: Callable[..., ReadmeSummary],
) -> None:
    text = '<p align="center">\n<img src="html-logo.svg">\n![logo](md-logo.svg)\n</p>\n\n# Acme\n'

    assert parse(readme(text)).logos == ("html-logo.svg",)


@pytest.mark.parametrize(
    "text",
    [
        "![Catalogo](catalogo.png) ![Logout](logout.svg)\n\n# Acme\n",
        "![build](https://img.shields.io/badge/build-logo-green)\n\n# Acme\n",
        '<picture><source srcset="dark-logo.svg"><img src="light.svg" alt="Acme"></picture>\n',
        "# Acme\n\nNo images.\n",
    ],
)
def test_images_that_do_not_say_logo_are_no_logos(
    parse: Callable[..., ReadmeSummary], text: str
) -> None:
    assert parse(readme(text)).logos == ()


def test_a_logo_source_is_kept_as_written_whatever_it_points_at(
    parse: Callable[..., ReadmeSummary],
) -> None:
    text = (
        '<img src="data:image/png;base64,AAAA" alt="logo">\n'
        '<img src="https://example.com/logo.svg">\n'
        '<img src="../../etc/logo.png">\n\n'
        "# Acme\n"
    )

    summary = parse(readme(text))

    assert summary.logos == (
        "data:image/png;base64,AAAA",
        "https://example.com/logo.svg",
        "../../etc/logo.png",
    )
    assert logo_candidates(summary.logos, GITHUB) == LOGO_FILES  # none names a file of the commit
