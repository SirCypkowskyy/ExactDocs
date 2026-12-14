"""Each domain README is generated from docstrings and must match them."""

import pytest

from write_readmes import NOTICE, PACKAGES, render


@pytest.mark.parametrize("package", PACKAGES, ids=lambda package: package.name)
def test_the_readme_is_generated_from_the_docstrings(package) -> None:
    readme = package / "README.md"
    assert readme.is_file(), "run `just readmes`"
    assert readme.read_text(encoding="utf-8") == render(package), "run `just readmes`"


def test_a_readme_says_it_is_generated_and_lists_every_part(tmp_path) -> None:
    package = tmp_path / "demo"
    (package / "sub").mkdir(parents=True)
    (package / "__init__.py").write_text('"""Demo: a title.\n\nMore about ``demo``."""\n')
    (package / "sub" / "__init__.py").write_text('"""Subpackage."""\n')
    (package / "_one.py").write_text('"""First module.\n\nDetails."""\n')
    (package / "two.py").write_text("x = 1\n")
    text = render(package)
    assert text.splitlines()[0] == NOTICE.format(source=(package / "__init__.py").as_posix())
    assert "Demo: a title.\n\nMore about `demo`.\n" in text
    assert "| `_one.py` | First module. |\n| `sub/` | Subpackage. |\n| `two.py` |  |" in text
