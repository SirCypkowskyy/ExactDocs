"""Steps for AsciiDoc documentation, imported like Markdown (#752).

The reading, outline and search steps are the reStructuredText ones (``restructuredtext_steps``).
"""

import shutil
from pathlib import Path

from behave import given, then
from behave.runner import Context

from steps.import_steps import articles_of

ASCIIDOC = Path(__file__).parents[2] / "tests" / "fixtures" / "asciidoc-docs"
"""The fixture AsciiDoc documentation; its ``guide/`` folder is copied into the branch."""


def _git(context: Context, *args: str) -> str:
    return context.fixture_git(*args, cwd=context.fixture_repo.path)


@given('a branch "{branch}" adds the fixture AsciiDoc documentation')
def step_branch(context: Context, branch: str) -> None:
    """Branch off ``main`` (Markdown in ``docs/``) and add the AsciiDoc ``guide/`` folder."""
    _git(context, "checkout", "-q", "-b", branch, "main")
    shutil.copytree(ASCIIDOC / "guide", context.fixture_repo.path / "guide")
    _git(context, "add", "-A")
    _git(context, "-c", "user.name=Fixture", "-c", "user.email=f@exactdocs.invalid",
         "commit", "-q", "-m", "docs: AsciiDoc documentation")  # fmt: skip
    _git(context, "checkout", "-q", "main")


@then('every AsciiDoc article of the fixture documentation is an article of "{ref}"')
def step_every_adoc(context: Context, ref: str) -> None:
    wanted = sorted(
        p.relative_to(ASCIIDOC).as_posix() for p in ASCIIDOC.joinpath("guide").rglob("*.adoc")
    )
    found = sorted(a["path"] for a in articles_of(context, ref))
    assert found == wanted, found  # not the example .java file
