"""Fixtures for single-importer and duplicate-export: who uses a public name, and from where."""

import pytest

from archcheck.dependencies import _exposure
from test_source_policy import findings

BRIDGES = "bootstrap/bridges/_ingestion"
DRIVING = "retrieval/adapters/driving"
TEXT = "def format_docs(): ...\ndef format_rules(): ...\ndef one_line(): ..."
USE = "from .text import tag_sources\ntag_sources()"


def hits(rule: str, files: dict[str, str]) -> list[tuple[str, str, int]]:
    (path, body), *others = files.items()
    found = findings(body, path, **dict(others))
    return [(r.path.removeprefix("exactdocs/"), r.symbol, r.line) for r in found if r.rule == rule]


def lone(files: dict[str, str]) -> list[tuple[str, str, int]]:
    return hits("single-importer", files)


def second(files: dict[str, str]) -> list[tuple[str, str, int]]:
    return hits("duplicate-export", files)


def message(files: dict[str, str], symbol: str) -> str:
    return next(r.message for r in findings("", "x.py", **files) if r.symbol == symbol)


def test_a_helper_with_one_caller_outside_its_package_is_reported_where_it_is_defined() -> None:
    files = {
        f"{BRIDGES}/_catalog_removed.py": "import os\n\ndef removal(): ...",
        "bootstrap/container.py": (
            f"from exactdocs.{BRIDGES.replace('/', '.')}._catalog_removed import removal\nremoval()"
        ),
    }
    assert lone(files) == [(f"{BRIDGES}/_catalog_removed.py", "removal", 3)]
    assert message(files, "removal").startswith("Only exactdocs.bootstrap.container imports")
    beside = {
        "catalog/use_cases/_text.py": "def removal(): ...",
        "catalog/use_cases_old.py": "from .use_cases._text import removal\nremoval()",
    }
    assert lone(beside) == [("catalog/use_cases/_text.py", "removal", 1)]


@pytest.mark.parametrize(
    ("helper", "caller"),
    [
        (f"{BRIDGES}/_catalog_removed.py", f"{BRIDGES}/_catalog_removals.py"),
        (f"{BRIDGES}/_catalog_removed.py", "bootstrap/bridges/_identity.py"),
        (f"{BRIDGES}/text/removed.py", "bootstrap/bridges/__init__.py"),
        ("catalog/_text.py", "catalog/use.py"),
        ("catalog/_text/__init__.py", "catalog/use.py"),
        ("catalog/_text.py", "catalog/adapters/driving/http.py"),
    ],
)
def test_a_private_module_keeps_its_helper_for_the_package_that_holds_it(helper, caller) -> None:
    """private-symbol forbids a private name across modules, so the public name is forced."""
    name = "exactdocs." + helper.removesuffix("/__init__.py").removesuffix(".py").replace("/", ".")
    files = {helper: "def removal(): ...", caller: f"from {name} import removal\nremoval()"}
    assert lone(files) == []


def test_a_split_does_not_charge_a_helper_shared_inside_the_old_module() -> None:
    users = {
        "catalog/a.py": "from .models import name_match, other\nname_match()\nother()",
        "catalog/b.py": "from .models import name_match, other\nother()\nname_match()",
    }
    shared = "def name_match(): return words()\ndef other(): return words()"
    assert lone({"catalog/models.py": "def words(): ...\n" + shared, **users}) == []
    split = {
        "catalog/models/__init__.py": (
            "from ._names import name_match, other\n__all__ = ['name_match', 'other']"
        ),
        "catalog/models/_names.py": "from ._words import words\n" + shared,
        "catalog/models/_words.py": "def words(): ...",
        **users,
    }
    assert lone(split) == []


@pytest.mark.parametrize(
    "caller",
    [
        "from .text import tag_sources\ntag_sources()",
        "from .text import tag_sources as tags\ndef run(): return tags()",
        "from . import text\ntext.tag_sources()",
        "import exactdocs.catalog.text\nexactdocs.catalog.text.tag_sources()",
        "from .facade import tag_sources\ntag_sources()",
        "from .facade import tag_sources\nclass A:\n    step = staticmethod(tag_sources)",
        "from .text import tag_sources\ntag_sources.cache_clear()",
    ],
)
def test_one_importer_counts_through_an_alias_a_module_and_a_facade(caller: str) -> None:
    files = {
        "catalog/text.py": (
            "def tag_sources(): ...\ndef _hidden(): ...\nclass Text: ...\n"
            "def again():\n    from .facade import tag_sources as mine\n    return mine()"
        ),
        "catalog/facade/__init__.py": "from ..text import tag_sources\n__all__ = ['tag_sources']",
        "catalog/use.py": caller,
    }
    assert lone(files) == [("catalog/text.py", "tag_sources", 1)]


def test_a_shared_helper_a_private_helper_and_an_unused_one_are_accepted() -> None:
    files = {
        "catalog/text.py": (
            "def tag_sources(): ...\n"
            "def _private(): ...\n"
            "def unused(): ...\n"
            "def own():\n    return _private()\n"
            "own()"
        ),
        "catalog/one.py": (
            "from .text import tag_sources, _private, own\ntag_sources(), _private(), own()"
        ),
        "catalog/two.py": "from .text import tag_sources\ntag_sources()",
    }
    assert lone(files) == [("catalog/text.py", "own", 4)]


def test_a_second_module_that_only_binds_the_function_is_a_second_importer() -> None:
    """A documented limit: uses are counted, and a binding is a use."""
    files = {
        "catalog/text.py": "def tag_sources(): ...",
        "catalog/use.py": USE,
        "catalog/keep.py": "from .text import tag_sources\n_KEEP = tag_sources",
    }
    assert lone(files) == []


def test_a_facade_that_only_passes_a_name_on_is_no_importer() -> None:
    files = {
        "catalog/models/thing.py": "def make(): ...\ndef other(): ...",
        "catalog/models/__init__.py": (
            "from .thing import make, other\n__all__ = ['make', 'other']"
        ),
        "catalog/use.py": "from .models import make\nmake()",
    }
    assert lone(files) == [("catalog/models/thing.py", "make", 1)]


def test_an_importer_counts_whether_it_reads_the_interface_or_the_private_module() -> None:
    files = {
        "moveproof/modules/__init__.py": (
            "from exactdocs.moveproof.modules._exports import export_lists, helper\n"
            "from exactdocs.moveproof.modules._deep._files import files\n"
            "__all__ = ['export_lists', 'files', 'helper']"
        ),
        "moveproof/modules/_exports.py": "def export_lists(): ...\ndef helper(): ...",
        "moveproof/modules/_deep/__init__.py": "",
        "moveproof/modules/_deep/_files.py": "def files(): ...",
        "moveproof/_prove.py": (
            "from exactdocs.moveproof.modules import export_lists, files\n"
            "from exactdocs.moveproof.modules._exports import helper\n"
            "export_lists(), files(), helper()"
        ),
    }
    assert lone(files) == [
        ("moveproof/modules/_deep/_files.py", "files", 1),
        ("moveproof/modules/_exports.py", "export_lists", 1),
        ("moveproof/modules/_exports.py", "helper", 2),
    ]
    assert second(files) == []


JUDGE = "def judge_id(): ...\ndef judge_prompt(): return judge_id()"


@pytest.mark.parametrize(
    ("flat", "package", "importer"),
    [
        ("catalog/models.py", "catalog/models", "catalog/judge.py"),
        ("catalog/models/judging.py", "catalog/models/judging", "catalog/judge.py"),
        (
            "catalog/adapters/driven/sdk.py",
            "catalog/adapters/driven/sdk",
            "catalog/adapters/driven/judge.py",
        ),
    ],
    ids=["layer", "public-topic-module-inside-a-layer", "adapter-module"],
)
def test_a_module_renamed_behind_a_facade_keeps_its_finding(flat, package, importer) -> None:
    """The issue's steps (#932): move it to ``<name>/_unsplit.py`` behind a re-exporting
    ``__init__``. The function has the same importer, so the finding stays."""
    use = f"from exactdocs.{package.replace('/', '.')} import judge_id\njudge_id()"
    after = {
        f"{package}/__init__.py": (
            "from ._unsplit import judge_id, judge_prompt\n__all__ = ['judge_id', 'judge_prompt']"
        ),
        f"{package}/_unsplit.py": JUDGE,
        importer: use,
    }
    assert lone({flat: JUDGE, importer: use}) == [(flat, "judge_id", 1)]
    assert lone(after) == [(f"{package}/_unsplit.py", "judge_id", 1)]


def test_turning_the_module_into_a_package_keeps_the_finding() -> None:
    flat = {"catalog/text.py": "def tag_sources(): ...", "catalog/use.py": USE}
    package = {"catalog/text/__init__.py": "def tag_sources(): ...", "catalog/use.py": USE}
    assert lone(flat) == [("catalog/text.py", "tag_sources", 1)]
    assert lone(package) == [("catalog/text/__init__.py", "tag_sources", 1)]


@pytest.mark.parametrize(
    "alias",
    [
        "tag_sources = _tag_sources",
        "from functools import partial\ntag_sources = partial(_tag_sources, 1)",
        "import functools\ntag_sources = functools.partial(_tag_sources, 1)",
        "tag_sources = lambda: _tag_sources()",
    ],
)
def test_a_public_alias_of_a_private_function_counts_as_the_function(alias: str) -> None:
    text = f"def _tag_sources(): ...\n{alias}\nLIMIT = 3"
    files = {"catalog/text.py": text, "catalog/use.py": USE}
    assert [(path, name) for path, name, _ in lone(files)] == [("catalog/text.py", "tag_sources")]
    registry = text.replace(alias, "tag_sources = register(_tag_sources)")
    assert lone({"catalog/text.py": registry, "catalog/use.py": USE}) == []


def test_a_function_in_a_constants_module_is_checked_and_a_class_is_not() -> None:
    files = {
        "catalog/thing.py": "class Thing: ...",
        "catalog/constants.py": "def limit(): ...\nMAX = 3\n_again = limit",
        "catalog/use.py": (
            "from .thing import Thing\nfrom .constants import limit, MAX, _again\n"
            "Thing(), limit(), MAX, _again()"
        ),
    }
    assert lone(files) == [("catalog/constants.py", "limit", 1)]


def test_an_importer_in_another_domain_needs_the_public_name() -> None:
    files = {
        "catalog/adapters/driving/http.py": "def router(): ...",
        "bootstrap/http.py": "from exactdocs.catalog.adapters.driving.http import router\nrouter()",
    }
    assert lone(files) == []


def test_the_console_script_and_the_stored_types_are_contracts_outside_the_source(
    tmp_path, monkeypatch
) -> None:
    files = {
        "bootstrap/cli.py": "def main(): ...\ndef helper(): ...",
        "bootstrap/run.py": "from .cli import main, helper\nmain(), helper()",
    }
    assert lone(files) == [("bootstrap/cli.py", "helper", 2)]
    monkeypatch.setattr(_exposure, "STORED_TYPES", tmp_path)
    (tmp_path / "jobs-1-notes.txt").write_text("exactdocs.bootstrap.cli.helper\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"no jobs-\*-types.txt or jobs-\*-errors.txt"):
        lone(files)
    (tmp_path / "jobs-1-errors.txt").write_text(
        "exactdocs.bootstrap.cli.helper\n", encoding="utf-8"
    )
    assert lone(files) == []


def test_the_message_advises_a_move_only_into_a_module_that_may_and_can_hold_it() -> None:
    advice = "Move it next to its only importer, or make it private there."
    user = "exactdocs.catalog.use_cases.use"
    files = {"catalog/use_cases/text.py": "def tag_sources(): ...", "catalog/use_cases/use.py": USE}
    assert message(files, "tag_sources") == f"Only {user} imports `tag_sources`. {advice}"
    fits = {**files, "catalog/use_cases/use.py": USE + "\n# line" * 297}
    assert message(fits, "tag_sources").endswith(advice)
    full = {**files, "catalog/use_cases/use.py": USE + "\n# line" * 298}
    assert message(full, "tag_sources") == f"Only {user} imports `tag_sources`."
    layered = {
        "retrieval/models.py": "def judge_prompt(): ...",
        "retrieval/adapters/driven/ai_judge_sdk.py": (
            "from exactdocs.retrieval.models import judge_prompt\njudge_prompt()"
        ),
    }
    assert message(layered, "judge_prompt") == (
        "Only exactdocs.retrieval.adapters.driven.ai_judge_sdk imports `judge_prompt`."
    )


def test_a_transport_that_exports_text_it_does_not_own_is_a_second_path() -> None:
    files = {
        f"{DRIVING}/mcp.py": (
            "from ._docs_text import (\n    format_docs,\n    format_rules,\n)\n"
            "from ._docs_text import one_line as _line\n"
            "__all__ = ['format_rules']\n"
            "def tool(): return format_docs(), _line()"
        ),
        f"{DRIVING}/_docs_text.py": TEXT,
    }
    assert second(files) == [(f"{DRIVING}/mcp.py", "format_rules", 1)]
    assert message(files, "format_rules") == (
        "`format_rules` is defined in exactdocs.retrieval.adapters.driving._docs_text. "
        "This module passes it on."
    )


@pytest.mark.parametrize(
    "caller",
    [
        "from .mcp import format_docs",
        "from .mcp import format_docs as text\ntext()",
        "from . import mcp\nmcp.format_docs()",
    ],
)
def test_a_name_read_through_another_importer_is_a_second_path(caller: str) -> None:
    files = {
        f"{DRIVING}/mcp.py": "import os\nfrom ._docs_text import format_docs, one_line as _line",
        f"{DRIVING}/_docs_text.py": TEXT,
        f"{DRIVING}/http.py": caller + "\nfrom .mcp import _line",
    }
    assert second(files) == [(f"{DRIVING}/mcp.py", "format_docs", 2)]


def test_package_facades_above_a_definition_are_one_path() -> None:
    files = {
        "bootstrap/bridges/__init__.py": "from ._retrieval import Reader\n__all__ = ['Reader']",
        "bootstrap/bridges/_retrieval/__init__.py": (
            "from ._reader import Reader\n__all__ = ['Reader']"
        ),
        "bootstrap/bridges/_retrieval/_reader.py": "class Reader: ...",
        "bootstrap/one.py": "from .bridges import Reader\nReader()",
        "bootstrap/two.py": "from .bridges._retrieval import Reader\nReader()",
    }
    assert second(files) == []


def test_a_facade_exports_only_what_sits_below_it() -> None:
    files = {
        "ingestion/__init__.py": "from .module import TagLocks\n__all__ = ['TagLocks']",
        "ingestion/module.py": "from .use_cases import TagLocks\nclass Module:\n    x: TagLocks",
        "ingestion/use_cases.py": "class TagLocks: ...",
        "catalog/__init__.py": "from exactdocs.ingestion import TagLocks\n__all__ = ['TagLocks']",
    }
    assert second(files) == [
        ("catalog/__init__.py", "TagLocks", 1),
        ("ingestion/module.py", "TagLocks", 1),
    ]


DTOS = {
    "catalog/dtos/__init__.py": (
        "from exactdocs.catalog.dtos._libraries import LibraryOut\n"
        "from exactdocs.catalog.models import HostKind\n"
        "__all__ = ['HostKind', 'LibraryOut']"
    ),
    "catalog/dtos/_libraries.py": (
        "from exactdocs.catalog.models import HostKind\nclass LibraryOut:\n    host: HostKind"
    ),
    "catalog/models.py": "class HostKind: ...",
}
READ = "from exactdocs.catalog.dtos import HostKind, LibraryOut\nHostKind, LibraryOut"


@pytest.mark.parametrize(
    "reader",
    [None, "bootstrap/bridges/_ingestion/_new.py", "catalog/adapters/driving/http.py"],
)
def test_a_dtos_facade_passes_field_types_on_to_readers_kept_away_from_models(reader) -> None:
    assert second({**DTOS, **({reader: READ} if reader else {})}) == []


@pytest.mark.parametrize(
    "reader", ["catalog/use_cases.py", "catalog/adapters/driven/sqlite.py", "catalog/module.py"]
)
def test_a_reader_that_may_import_models_makes_the_facade_a_second_path(reader: str) -> None:
    files = {**DTOS, "bootstrap/bridges/_ingestion/_new.py": READ, reader: READ}
    assert second(files) == [("catalog/dtos/__init__.py", "HostKind", 2)]


def test_only_a_boundary_layer_passes_on_and_only_inner_names_of_its_own_domain() -> None:
    read = "from exactdocs.catalog.{} import {}\n{}"
    files = {
        "catalog/models.py": "from .constants import JobKind\nclass Model:\n    kind: JobKind",
        "catalog/constants.py": "class JobKind: ...",
        "catalog/dtos.py": (
            "from exactdocs.ingestion.models import Chunk\n"
            "from exactdocs.catalog.use_cases import Run\n"
            "class Out:\n    chunk: Chunk\n    run: Run"
        ),
        "catalog/use_cases.py": "class Run: ...",
        "ingestion/models.py": "class Chunk: ...",
        "bootstrap/one.py": read.format("models", "JobKind", "JobKind"),
        "bootstrap/two.py": read.format("dtos", "Chunk, Run", "Chunk, Run"),
    }
    assert second(files) == [
        ("catalog/dtos.py", "Chunk", 1),
        ("catalog/dtos.py", "Run", 2),
        ("catalog/models.py", "JobKind", 1),
    ]


def test_a_constants_module_renames_a_constant_but_passes_nothing_on() -> None:
    files = {
        "ingestion/models.py": "from ._chunks import ArticleChunk, Other",
        "ingestion/_chunks.py": "class ArticleChunk: ...\nclass Other: ...",
        "ingestion/_limits.py": "MAX_LIMIT = 1\nclass HostKind: ...",
        "ingestion/constants.py": (
            "from ._limits import MAX_LIMIT, HostKind\nMAX_LISTED = MAX_LIMIT"
        ),
        "ingestion/use.py": (
            "from .models import ArticleChunk, Other\n"
            "from .constants import MAX_LISTED, MAX_LIMIT, HostKind"
        ),
    }
    assert second(files) == [
        ("ingestion/constants.py", "HostKind", 1),
        ("ingestion/constants.py", "MAX_LIMIT", 1),
        ("ingestion/models.py", "Other", 1),
    ]


def test_an_import_cycle_names_no_second_path() -> None:
    assert second({"catalog/a.py": "from .b import x", "catalog/b.py": "from .a import x"}) == []


def test_a_constants_package_passes_on_a_constant_its_topic_module_renames() -> None:
    files = {
        "ingestion/constants/__init__.py": (
            "from exactdocs.ingestion.constants._limits import MAX_LISTED\n__all__ = ['MAX_LISTED']"
        ),
        "ingestion/constants/_limits.py": (
            "from exactdocs.catalog.constants import MAX_LIMIT\nMAX_LISTED = MAX_LIMIT"
        ),
        "catalog/constants.py": "MAX_LIMIT = 1",
        "ingestion/use.py": "from .constants import MAX_LISTED\nMAX_LISTED",
    }
    assert second(files) == []
