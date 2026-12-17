"""Each domain README is generated from docstrings and must match them."""

import re

import pytest

from write_readmes import NOTICE, PACKAGES, ROOT, docstring, render

DOCS_SITE = re.compile(
    r"https://sircypkowskyy\.github\.io/ExactDocs/([\w/-]*?)/?(?:#[\w-]*)?(?=[\s)>]|$)"
)
"""A link to a page of the docs site, with the page's path."""


@pytest.mark.parametrize("package", PACKAGES, ids=lambda package: package.name)
def test_the_readme_is_generated_from_the_docstrings(package) -> None:
    readme = package / "README.md"
    assert readme.is_file(), "run `just readmes`"
    assert readme.read_text(encoding="utf-8") == render(package), "run `just readmes`"


def test_every_module_has_a_docstring() -> None:
    """Each README row needs one, so subpackages count too: ``errors/`` as much as ``errors.py``."""
    missing = {
        str(module.relative_to(package.parent))
        for package in PACKAGES
        for module in [*package.glob("*.py"), *package.glob("*/__init__.py")]
        if not docstring(module)
    }
    assert missing == set()


@pytest.mark.parametrize("package", PACKAGES, ids=lambda package: package.name)
def test_docs_links_point_at_existing_pages(package) -> None:
    for path in DOCS_SITE.findall(render(package)):
        page = ROOT / "docs" / path
        assert page.with_suffix(".md").is_file() or (page / "index.md").is_file(), path


def test_a_readme_says_it_is_generated_and_lists_every_part(tmp_path) -> None:
    package = tmp_path / "demo"
    (package / "sub").mkdir(parents=True)
    (package / "__init__.py").write_text('"""Demo: a title.\n\nMore about ``demo``."""\n')
    (package / "sub" / "__init__.py").write_text('"""Subpackage."""\n')
    (package / "_one.py").write_text('"""First module.\n\nDetails."""\n')
    (package / "one.py").write_text('"""Either ``str | None`` or a value."""\n')
    (package / "two.py").write_text("x = 1\n")
    text = render(package)
    assert text.splitlines()[0] == NOTICE
    assert "Demo: a title.\n\nMore about ``demo``.\n" in text
    assert (
        "| `_one.py` | First module. |\n"
        "| `one.py` | Either ``str \\| None`` or a value. |\n"
        "| `sub/` | Subpackage. |\n"
        "| `two.py` |  |"
    ) in text
