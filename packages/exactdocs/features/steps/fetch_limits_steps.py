"""Steps for the settings that bound what one preview or fetch may read (#694)."""

import os
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import tempfile
from contextlib import ExitStack
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace

from behave import given, then, when
from behave.runner import Context

from exactdocs.bootstrap.settings import Settings
from steps.http_steps import running_with
from steps.import_steps import import_version

# `ls-tree -r -z` prints `<mode> blob <40 hex>\t<path>\0` per file: 54 bytes besides the path.
_ENTRY_BYTES = len("100644 blob ") + 40 + len("\t") + len("\0")
_SETTINGS = (
    "EXACTDOCS_MAX_TREE_LISTING_BYTES",
    "EXACTDOCS_MAX_FETCH_FILES",
    "EXACTDOCS_MAX_FETCH_BYTES",
)
_IMAGE = "img/big.png"


def _commit_files(
    context: Context, paths: list[str], content: bytes, others: dict[str, bytes] | None = None
) -> None:
    """Commit every path with the same content, without writing them (`git fast-import`).

    The repository is the scenario's own, served like a real host (blob-less fetches allowed),
    with `main` and the tag `v1.0.0` on its one commit. ``others`` are files of their own content.
    """
    base = Path(tempfile.mkdtemp(prefix="exactdocs-limits-"))
    context.add_cleanup(shutil.rmtree, base, ignore_errors=True)
    path = base / "fixture" / "docs-repo"
    git = context.fixture_git
    path.mkdir(parents=True)
    git("init", "-q", "-b", "main", cwd=path)
    git("config", "uploadpack.allowFilter", "true", cwd=path)
    git("config", "uploadpack.allowAnySHA1InWant", "true", cwd=path)
    blobs = [content, *(others or {}).values()]
    stream = [
        *(b"blob\nmark :%d\ndata %d\n%b\n" % (n, len(b), b) for n, b in enumerate(blobs, 1)),
        b"commit refs/heads/main\ncommitter t <t@t.invalid> 0 +0000\ndata 1\nx\n",
        *(f"M 100644 :1 {p}\n".encode() for p in paths),
        *(f"M 100644 :{n} {p}\n".encode() for n, p in enumerate(others or {}, 2)),
    ]
    git_bin = shutil.which("git")
    assert git_bin, "git is required"
    # fast-import reads its stream from stdin, which the fixture's `git` helper does not take.
    subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # git, a fixed command
        [git_bin, "fast-import", "--quiet"], input=b"".join(stream), cwd=path, check=True
    )
    git("tag", "v1.0.0", "main", cwd=path)
    context.import_repo = SimpleNamespace(path=path, file_url=path.as_uri())


@given("a repository whose tree listing is {mb:d} MB and holds {n:d} files")
def step_big_tree(context: Context, mb: int, n: int) -> None:
    width = mb * 10**6 // n - _ENTRY_BYTES + 1  # rounds the listing up past `mb` MB
    paths = []
    for i in range(n):
        name = f"packages/pkg-{i // 500:04d}/docs/page-{i:06d}-"
        paths.append(name + "x" * max(0, width - len(name) - len(".md")) + ".md")
    _commit_files(context, paths, b"# Page\n")
    listing = context.fixture_git("ls-tree", "-r", "-z", "main", cwd=context.import_repo.path)
    assert len(listing) >= mb * 10**6, len(listing)
    context.tree_files = n


@given("a selection that checks out {n:d} files")
def step_many_files(context: Context, n: int) -> None:
    paths = ["docs/index.md", *(f"docs/data/item-{i:05d}.json" for i in range(n - 1))]
    _commit_files(context, paths, b"# Index\n\nSome words.\n")


@given("a selection that checks out {n:d} articles of {size:d} bytes each")
def step_big_articles(context: Context, n: int, size: int) -> None:
    _commit_files(context, [f"docs/article-{i}.md" for i in range(n)], b"# A\n" + b"x" * size)


@given("a selection whose article references an image of {size:d} bytes outside it")
def step_big_outside_image(context: Context, size: int) -> None:
    image = b"\x89PNG\r\n\x1a\n" + os.urandom(size - 8)  # random: git cannot compress it
    _commit_files(context, ["docs/index.md"], b"# Index\n\n![](../img/big.png)\n", {_IMAGE: image})


@given("ExactDocs runs with its default limits")
def step_default_limits(context: Context) -> None:
    del context
    for name in _SETTINGS:
        assert name not in os.environ, name


@given("EXACTDOCS_{name} is set to {value:d}")
def step_setting(context: Context, name: str, value: int) -> None:
    name = f"EXACTDOCS_{name}"
    assert name in _SETTINGS, name
    earlier = os.environ.get(name)
    os.environ[name] = str(value)
    context.add_cleanup(
        lambda: os.environ.pop(name) if earlier is None else os.environ.update({name: earlier})
    )


def _start(context: Context) -> None:
    """Serve ExactDocs on settings read from the environment, with the system git."""
    stack = ExitStack()
    context.add_cleanup(stack.close)
    data_dir = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="exactdocs-")))
    running_with(context, stack, Settings(data_dir=data_dir))
    context.library_added = False


@when("an admin previews it to add it as a library")
def step_preview(context: Context) -> None:
    _start(context)
    context.response = context.client.post(
        "/api/v1/repositories/preview", json={"url": context.import_repo.file_url, "ref": "main"}
    )


@when("the version is imported")
def step_import(context: Context) -> None:
    _start(context)
    import_version(context, "v1.0.0", include_paths=["docs/"])


@then("the preview lists its files")
def step_listed(context: Context) -> None:
    assert context.response.status_code == HTTPStatus.OK, context.response.text
    body = context.response.json()
    assert body["total"] == context.tree_files, body["total"]
    assert body["files"], body


@then('the import does not fail with "{code}"')
def step_not_failed(context: Context, code: str) -> None:
    job = context.job
    assert job["error_code"] != code, job
    assert job["state"] == "succeeded", job


@then('the import fails with "{code}" naming {setting}')
def step_fails_naming(context: Context, code: str, setting: str) -> None:
    job = context.job
    assert (job["state"], job["error_code"]) == ("failed", code), job
    assert setting in job["error"], job


@then('it fails with "{code}"')
def step_refused(context: Context, code: str) -> None:
    assert context.response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, context.response.text
    assert context.response.json()["error"] == code, context.response.json()


@then("the message names {setting}")
def step_message_names(context: Context, setting: str) -> None:
    assert setting in context.response.json()["detail"], context.response.json()


@then('the job lists the image "{path}" as skipped with a reason naming {setting}')
def step_image_skip_names(context: Context, path: str, setting: str) -> None:
    found = [p for p in context.job["problems"] if p["path"] == path]
    assert [p["code"] for p in found] == ["too_large"], context.job["problems"]
    assert setting in found[0]["reason"], found
