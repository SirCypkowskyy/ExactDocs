"""Steps for DocBook XML documentation, imported like Markdown (#753).

The reading, outline and search steps are the reStructuredText ones (``restructuredtext_steps``).
"""

import shutil
from http import HTTPStatus
from pathlib import Path

from behave import given, then
from behave.runner import Context

from steps.import_steps import LIBRARY

DOCBOOK = Path(__file__).parents[2] / "tests" / "fixtures" / "docbook-docs"
"""The fixture DocBook documentation; its ``doc/`` folder is copied into the branch."""


def _git(context: Context, *args: str) -> str:
    return context.fixture_git(*args, cwd=context.fixture_repo.path)


@given('a branch "{branch}" adds the fixture DocBook documentation')
def step_branch(context: Context, branch: str) -> None:
    """Branch off ``main`` (Markdown in ``docs/``) and add the DocBook ``doc/`` folder."""
    _git(context, "checkout", "-q", "-b", branch, "main")
    shutil.copytree(DOCBOOK / "doc", context.fixture_repo.path / "doc")
    _git(context, "add", "-A")
    _git(context, "-c", "user.name=Fixture", "-c", "user.email=f@exactdocs.invalid",
         "commit", "-q", "-m", "docs: DocBook documentation")  # fmt: skip
    _git(context, "checkout", "-q", "main")


@then('the job skips "{path}" because "{reason}"')
def step_skipped_because(context: Context, path: str, reason: str) -> None:
    listed = [(p["path"], p["code"], p["reason"], p["is_skip"]) for p in context.job["problems"]]
    assert (path, "unparsable", reason, True) in listed, listed


@then('no markup problem of the job names "{name}"')
def step_no_problem_names(context: Context, name: str) -> None:
    listed = [(p["path"], p["reason"]) for p in context.job["problems"] if p["code"] == "markup"]
    assert not [reason for _, reason in listed if name in reason], listed


@then('the code block of "{path}" of "{ref}" is, whole:')
def step_code_block(context: Context, path: str, ref: str) -> None:
    response = context.client.get(
        f"/api/v1/libraries{LIBRARY}/article", params={"path": path, "ref": ref}
    )
    assert response.status_code == HTTPStatus.OK, response.text
    content = response.json()["content"]
    assert f"\n```\n{context.text}\n```\n" in content, content
