"""Directory rules: package width, sibling families and module names."""

from pathlib import PurePosixPath

import pytest

from archcheck import parse
from archcheck.constants import FAMILY_EXEMPT, FILLER_WORDS, MAX_FAMILY, MAX_MODULES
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
    pair = ["exactdocs/bootstrap/ai/models_sdk.py", "exactdocs/bootstrap/_ai_models.py"]
    assert not layout(*pair, "exactdocs/bootstrap/aiohttp.py")
    assert layout(*pair, "exactdocs/bootstrap/ai.py") == {
        ("exactdocs/bootstrap/__init__.py", "module-family", "ai_*", MAX_FAMILY + 1)
    }


def test_verbs_and_negations_do_not_make_a_family() -> None:
    words = "no get list check save delete set find make build"
    assert set(words.split()) == FAMILY_EXEMPT
    for word in sorted(FAMILY_EXEMPT):
        assert not layout(*(f"exactdocs/catalog/x/_{word}_{name}.py" for name in "abc"))


def test_a_name_must_not_repeat_its_package_or_end_in_filler() -> None:
    passing = {
        "exactdocs/bootstrap/cli/cli.py",
        "exactdocs/retrieval/_providers/_provider.py",
        "exactdocs/retrieval/_providers/_profiles.py",
        "exactdocs/retrieval/clients.py",
        "exactdocs/retrieval/helpers_index.py",
    }
    failing = {
        "exactdocs/bootstrap/cli/cli_library.py",
        "exactdocs/bootstrap/cli/run_cli.py",
        "exactdocs/bootstrap/wiring/identity.py",
        "exactdocs/retrieval/_providers/_list_providers.py",
        "exactdocs/retrieval/_providers/_get_provider.py",
        "exactdocs/retrieval/_providers/provider_roles.py",
        "exactdocs/retrieval/role/_check_roles.py",
        "exactdocs/retrieval/text_utils.py",
        "exactdocs/retrieval/utils.py",
        "exactdocs/retrieval/_helpers.py",
        "exactdocs/retrieval/common.py",
        "exactdocs/catalog/misc.py",
        "exactdocs/catalog/impl.py",
    }
    found = layout(*passing, *failing)
    assert {path for path, rule, _, _ in found if rule == "module-name"} == failing


FILLER = ("wiring", "utils", "util", "helpers", "helper", "misc", "common", "stuff", "impl")


@pytest.mark.parametrize("word", FILLER)
def test_each_filler_word_is_rejected_bare_and_as_a_last_word(word: str) -> None:
    assert FILLER_WORDS == FILLER
    paths = {f"exactdocs/catalog/{word}.py", f"exactdocs/catalog/_text_{word}.py"}
    assert {path for path, rule, _, _ in layout(*paths) if rule == "module-name"} == paths
    assert not layout(f"exactdocs/catalog/{word}_index.py")
