"""Directory rules: package width, sibling families and module names."""

from pathlib import PurePosixPath

from archcheck import parse
from archcheck.constants import MAX_FAMILY, MAX_MODULES
from archcheck.report import analyze


def layout(*paths: str) -> set[tuple[str, str, str, int]]:
    modules = [parse(PurePosixPath("packages/exactdocs/src") / path, "") for path in paths]
    return {
        (str(item.path).removeprefix("packages/exactdocs/src/"), item.rule, item.symbol, item.value)
        for item in analyze(modules).diagnostics
        if item.rule in {"package-width", "module-family", "module-name"}
    }


def test_a_package_holds_at_most_nine_modules_besides_its_init() -> None:
    names = [f"exactdocs/catalog/x/m{i}.py" for i in range(MAX_MODULES)]
    assert not layout("exactdocs/catalog/x/__init__.py", *names)
    assert layout(*names, "exactdocs/catalog/x/extra.py") == {
        ("exactdocs/catalog/x/__init__.py", "package-width", "modules", MAX_MODULES + 1)
    }


def test_subpackages_and_alembic_revisions_do_not_count() -> None:
    names = [f"exactdocs/catalog/x/m{i}.py" for i in range(MAX_MODULES)]
    nested = [f"exactdocs/catalog/x/sub{i}/__init__.py" for i in range(5)]
    revisions = [f"exactdocs/bootstrap/migrations/versions/r{i}.py" for i in range(20)]
    assert not layout(*names, *nested, *revisions)


def test_three_siblings_with_one_prefix_belong_in_a_subpackage() -> None:
    pair = ["exactdocs/bootstrap/ai_sdk.py", "exactdocs/bootstrap/_ai_models.py"]
    assert not layout(*pair, "exactdocs/bootstrap/aiohttp.py")
    assert layout(*pair, "exactdocs/bootstrap/ai.py") == {
        ("exactdocs/bootstrap/__init__.py", "module-family", "ai_*", MAX_FAMILY + 1)
    }


def test_a_name_must_not_repeat_its_package_or_end_in_filler() -> None:
    found = layout(
        "exactdocs/bootstrap/cli/cli_library.py",
        "exactdocs/bootstrap/cli/run_cli.py",
        "exactdocs/bootstrap/cli/cli.py",
        "exactdocs/bootstrap/_identity_wiring.py",
        "exactdocs/retrieval/_providers/_list_providers.py",
        "exactdocs/retrieval/text_utils.py",
        "exactdocs/retrieval/clients.py",
        "exactdocs/retrieval/helpers_index.py",
    )
    assert {path for path, rule, _, _ in found if rule == "module-name"} == {
        "exactdocs/bootstrap/cli/cli_library.py",
        "exactdocs/bootstrap/cli/run_cli.py",
        "exactdocs/bootstrap/_identity_wiring.py",
        "exactdocs/retrieval/_providers/_list_providers.py",
        "exactdocs/retrieval/text_utils.py",
    }
