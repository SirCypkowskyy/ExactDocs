"""Fixtures for single-importer and duplicate-export: who uses a public name, and from where."""

import pytest

from test_source_policy import findings

BRIDGES = "bootstrap/bridges/_ingestion"
DRIVING = "retrieval/adapters/driving"
TEXT = "def format_docs(): ...\ndef format_rules(): ...\ndef one_line(): ..."


def hits(rule: str, files: dict[str, str]) -> list[tuple[str, str, int]]:
    (path, body), *others = files.items()
    found = findings(body, path, **dict(others))
    return [(r.path.removeprefix("exactdocs/"), r.symbol, r.line) for r in found if r.rule == rule]


def lone(files: dict[str, str]) -> list[tuple[str, str, int]]:
    return hits("single-importer", files)


def second(files: dict[str, str]) -> list[tuple[str, str, int]]:
    return hits("duplicate-export", files)


def test_a_bridge_helper_with_one_caller_is_reported_where_it_is_defined() -> None:
    files = {
        f"{BRIDGES}/_catalog_removed.py": "import os\n\ndef removal(): ...",
        f"{BRIDGES}/_catalog_removals.py": (
            "from ._catalog_removed import removal\n"
            "class CatalogRemovals:\n    def run(self): return removal()"
        ),
    }
    assert lone(files) == [(f"{BRIDGES}/_catalog_removed.py", "removal", 3)]
    message = next(r.message for r in findings("", "x.py", **files) if r.symbol == "removal")
    assert "exactdocs.bootstrap.bridges._ingestion._catalog_removals" in message


@pytest.mark.parametrize(
    "caller",
    [
        "from ._text import tag_sources\ntag_sources()",
        "from ._text import tag_sources as tags\ndef run(): return tags()",
        "from . import _text as text\ntext.tag_sources()",
        "import exactdocs.catalog._text\nexactdocs.catalog._text.tag_sources()",
        "from .facade import tag_sources\ntag_sources()",
        "from .facade import tag_sources\nclass A:\n    step = staticmethod(tag_sources)",
        "from ._text import tag_sources\ntag_sources.cache_clear()",
    ],
)
def test_one_importer_counts_through_an_alias_a_module_and_a_facade(caller: str) -> None:
    files = {
        "catalog/_text.py": (
            "def tag_sources(): ...\ndef _hidden(): ...\nclass Text: ...\n"
            "def again():\n    from .facade import tag_sources as mine\n    return mine()"
        ),
        "catalog/facade/__init__.py": (
            "from .._text import tag_sources\n__all__ = ['tag_sources']"
        ),
        "catalog/use.py": caller,
    }
    assert lone(files) == [("catalog/_text.py", "tag_sources", 1)]


def test_a_shared_helper_a_private_helper_and_an_unused_one_are_accepted() -> None:
    files = {
        "catalog/_text.py": (
            "def tag_sources(): ...\n"
            "def _private(): ...\n"
            "def unused(): ...\n"
            "def own():\n    return _private()\n"
            "own()"
        ),
        "catalog/one.py": (
            "from ._text import tag_sources, _private, own\ntag_sources(), _private(), own()"
        ),
        "catalog/two.py": "from ._text import tag_sources\ntag_sources()",
    }
    assert lone(files) == [("catalog/_text.py", "own", 4)]


def test_a_facade_that_only_passes_a_name_on_is_no_importer() -> None:
    files = {
        "catalog/models/_thing.py": "def make(): ...\ndef other(): ...",
        "catalog/models/__init__.py": (
            "from ._thing import make, other\n__all__ = ['make', 'other']"
        ),
        "catalog/use.py": "from .models import make\nmake()",
    }
    assert lone(files) == [("catalog/models/_thing.py", "make", 1)]


def test_a_class_and_a_function_in_a_constants_module_are_left_to_their_own_rules() -> None:
    files = {
        "catalog/thing.py": "class Thing: ...",
        "catalog/constants.py": "def limit(): ...",
        "catalog/use.py": (
            "from .thing import Thing\nfrom .constants import limit\nThing(), limit()"
        ),
    }
    assert lone(files) == []


def test_an_importer_in_another_domain_needs_the_public_name() -> None:
    files = {
        "catalog/adapters/driving/http.py": "def router(): ...",
        "bootstrap/http.py": "from exactdocs.catalog.adapters.driving.http import router\nrouter()",
    }
    assert lone(files) == []


def test_the_console_script_is_a_contract_outside_the_source() -> None:
    files = {
        "bootstrap/cli.py": "def main(): ...\ndef helper(): ...",
        "bootstrap/run.py": "from .cli import main, helper\nmain(), helper()",
    }
    assert lone(files) == [("bootstrap/cli.py", "helper", 2)]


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


def test_a_renamed_constant_and_a_stored_step_path_are_not_second_paths() -> None:
    files = {
        "ingestion/models.py": "from ._chunks import ArticleChunk, Other",
        "ingestion/_chunks.py": "class ArticleChunk: ...\nclass Other: ...",
        "ingestion/_limits.py": "MAX_LIMIT = 1",
        "ingestion/constants.py": "from ._limits import MAX_LIMIT\nMAX_LISTED = MAX_LIMIT",
        "ingestion/use.py": (
            "from .models import ArticleChunk, Other\nfrom .constants import MAX_LISTED, MAX_LIMIT"
        ),
    }
    assert second(files) == [("ingestion/models.py", "Other", 1)]


def test_an_import_cycle_names_no_second_path() -> None:
    assert second({"catalog/a.py": "from .b import x", "catalog/b.py": "from .a import x"}) == []
