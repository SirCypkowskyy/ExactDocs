"""Fixtures for builder-origins: the modules of the record fields a builder reads count (#980)."""

from pathlib import PurePosixPath

import pytest

from archcheck import parse, read_sources
from archcheck.report import analyze
from archcheck.source import Index

PORTS = {f"catalog/{name}.py": "class Port: ..." for name in "abcdef"}
"""One port per module, each module named by its initial."""
RECORD = '''"""Records."""
from dataclasses import dataclass, field
from typing import Literal, Optional
from exactdocs.catalog import a, b
from exactdocs.catalog.c import Port as C
from exactdocs.bootstrap.inner import Inner


@dataclass
class Record:
    first: a.Port
    second: b.Port | None = None
    third: "C" = field(default=None)
    inner: Optional[Inner] = None
    nested: "Inner | None" = None
    size: int = 0
    kind: Literal["first"] = "first"

    def method(self) -> None: ...


@dataclass
class Child(Record):
    extra: Local = None


class Local:
    deep: "Inner"
'''
"""A record: three ports, a nested group (``Inner``), a value and a subclass."""
INNER = "from exactdocs.catalog import d\nclass Inner:\n    deep: d.Port\n    other: list[d.Port]\n"
"""A group of adapters nested in ``Record``."""
FACADE = {
    "bootstrap/grouped/__init__.py": "from ._held import Held\n__all__ = ['Held']",
    "bootstrap/grouped/_held.py": "from exactdocs.catalog import e\nclass Held:\n    port: e.Port",
}
"""A record behind a package facade."""
HEAD = (
    "from exactdocs.bootstrap.record import Record, Child\n"
    "from exactdocs.bootstrap.grouped import Held\n"
)


def inventory(code: str):
    sources = {
        **PORTS,
        **FACADE,
        "bootstrap/record.py": RECORD,
        "bootstrap/inner.py": INNER,
        "bootstrap/assembly.py": HEAD + code,
    }
    return analyze(
        [parse(PurePosixPath("exactdocs") / path, body) for path, body in sources.items()]
    )


def short(found: list[str]) -> str:
    """Initials of the catalog modules, then ``+inner`` for the nested group's module."""
    ports = sorted(m.rpartition(".")[2] for m in found if m.startswith("exactdocs.catalog."))
    inner = ["+inner"] if "exactdocs.bootstrap.inner" in found else []
    return " ".join(ports + inner)


def origins(code: str, name: str = "build") -> tuple[str, str]:
    """What a builder is charged for in its own body, then with the helpers it reaches."""
    builder = inventory(code).builders[f"exactdocs.bootstrap.assembly.{name}"]
    return short(builder.origins), short(builder.expanded_origins)


@pytest.mark.parametrize(
    ("code", "charged"),
    [
        # Each field read counts the modules of its annotation.
        ("def build(r: Record): return r.first", "a"),
        ("def build(r: Record): return r.first, r.second", "a b"),
        ("def build(r: Record): return r.third", "c"),
        ("def build(r: Record | None): return r and r.first", "a"),
        ("def build(r: 'Record'): return r.first", "a"),
        ("def build(*, r: Record): return use(port=r.second)", "b"),
        ("async def build(r: Record): return await r.first.read()", "a"),
        ("def build(r: Record): return r.first.port.deeper", "a"),
        ("def build(r: Record):\n    first, second = r.first, r.second\n    return first", "a b"),
        # A nested group counts its own module and the fields read through it.
        ("def build(r: Record): return r.inner", "+inner"),
        ("def build(r: Record): return r.inner.deep", "d +inner"),
        ("def build(r: Record): return r.nested.deep", "d +inner"),
        ("def build(r: Record):\n    inner = r.inner\n    return inner.deep", "d +inner"),
        ("def build(r: Record):\n    a = r.inner\n    b = a\n    return b.deep", "d +inner"),
        # A local bound to something else as well is not typed: only the read itself counts.
        ("def build(r: Record):\n    a = other()\n    a = r.inner\n    return a.deep", "+inner"),
        ("def build(r: Record): return r.inner.other", "d +inner"),
        # Annotated locals, subclasses, a facade and nested functions.
        ("def build():\n    r: Record = make()\n    return r.first", "a"),
        ("def build(c: Child): return c.first, c.extra.deep.deep", "a d +inner"),
        ("def build(h: Held): return h.port", "e"),
        ("def build(r: Record):\n    def inner(): return r.second\n    return inner", "b"),
        ("def build(r: Record): return [x for x in r.first]", "a"),
    ],
)
def test_a_record_field_the_builder_reads_counts_as_its_origin(code: str, charged: str) -> None:
    assert origins(code) == (charged, charged)


@pytest.mark.parametrize(
    "code",
    [
        "def build(r: Record): return use(r)",
        "def build(r: Record): return r.size, r.kind, r.method()",
        "def build(r: Record): return r.missing",
        "def build(r): return r.first",
        "def build(r: Record):\n    def inner(r): return r.first\n    return inner",
        "def build(r: Record): return map(lambda r: r.first, items)",
        "def build(r: Record):\n    r = other()\n    return r.first",
        "def build(r: list[Record]): return r.first",
        "def build(items: Record): return [r.first for r in items]",
    ],
)
def test_a_record_read_no_field_of_adds_none_of_its_fields(code: str) -> None:
    assert origins(code) == ("", "")


def test_a_helper_of_the_module_that_reads_a_field_charges_the_builder() -> None:
    code = "def _first(r: Record): return r.first\ndef build(r: Record): return _first(r), r.second"
    assert origins(code) == ("b", "a b")
    found = inventory(code).builders["exactdocs.bootstrap.assembly.build"]
    assert "exactdocs.bootstrap.record" in found.origins


def test_a_builder_that_reads_no_record_field_measures_as_before() -> None:
    code = "def build(r: Record, x: a.Port): return use(r, x)"
    builder = inventory("from exactdocs.catalog import a\n" + code).builders[
        "exactdocs.bootstrap.assembly.build"
    ]
    assert builder.origins == ["exactdocs.bootstrap.record", "exactdocs.catalog.a"]
    assert builder.field_origins == []


def test_the_finding_names_the_modules_only_record_fields_bring() -> None:
    modules = {f"catalog/source{i}.py": "class Service: ..." for i in range(16)}
    imports = "\n".join(
        f"from exactdocs.catalog.source{i} import Service as S{i}" for i in range(16)
    )
    record = "@dataclass\nclass Wide:\n" + "".join(f"    f{i}: S{i}\n" for i in range(16))
    sources = {
        **modules,
        "bootstrap/wide.py": f"from dataclasses import dataclass\n{imports}\n{record}",
        "bootstrap/assembly.py": "from exactdocs.bootstrap.wide import Wide\n"
        "def build(w: Wide):\n    return " + ", ".join(f"w.f{i}" for i in range(15)),
    }
    report = analyze([parse(PurePosixPath("exactdocs") / p, b) for p, b in sources.items()])
    found = [d for d in report.diagnostics if d.rule == "builder-origins"]
    assert [(d.symbol, d.value) for d in found] == [("build", 16)]
    assert "16 of them in its own body (15 only through record fields)" in found[0].message
    builder = report.builders["exactdocs.bootstrap.assembly.build"]
    assert builder.field_origins == sorted(f"exactdocs.catalog.source{i}" for i in range(15))


SEARCH_PORTS = {
    "searchable": "SearchableVersions",
    "libraries": "Libraries",
    "defaults": "DefaultVersions",
    "manifests": "ActiveManifests",
    "renames": "RenamedPaths",
    "suggestions": "ArticleSuggestions",
    "known_versions": "LibraryVersions",
    "access": "AccessPolicy",
    "chunks": "ChunkRepository",
    "search": "SearchIndex",
    "tracer": "SearchTracer",
}
"""The eleven driven ports ``Searches.build`` reads through record fields, as #980 lists them."""


SEARCHING = """from exactdocs.retrieval.module._catalog import CatalogReads
from exactdocs.retrieval.module._foundation import Foundation
from exactdocs.retrieval.module._policy import SearchPolicy
class Searches:
    @classmethod
    def build(cls, *, catalog: CatalogReads, policy: SearchPolicy, shared: Foundation):
        versions, access, tracer = catalog.searchable, policy.access, shared.tracer
        chunks, search = shared.backends.chunks, shared.backends.search
        return cls(versions, access, tracer, chunks, search, catalog.libraries,
            catalog.defaults, catalog.manifests, catalog.renames, catalog.suggestions,
            catalog.known_versions)
"""
"""`Searches.build` as it reads its three records."""


def test_a_searches_shaped_builder_counts_each_port_it_reads_through_three_records() -> None:
    """``Searches.build`` in small: seven catalog ports, the policy's access, and two indexes and
    the tracer through ``Foundation`` and its nested ``Backends``, each port in its own module."""
    ports = {
        f"retrieval/ports/{name}.py": f"class {kind}: ..." for name, kind in SEARCH_PORTS.items()
    }

    def record(name: str, fields: dict[str, str]) -> str:
        imports = "".join(
            f"from exactdocs.retrieval.ports.{f} import {kind}\n" for f, kind in fields.items()
        )
        body = "".join(f"    {f}: {kind} | None = None\n" for f, kind in fields.items())
        return f"{imports}class {name}:\n{body}"

    catalog = {f: SEARCH_PORTS[f] for f in list(SEARCH_PORTS)[:7]}
    sources = {
        **ports,
        "retrieval/module/_catalog.py": record("CatalogReads", catalog),
        "retrieval/module/_policy.py": record("SearchPolicy", {"access": "AccessPolicy"}),
        "retrieval/module/_backends.py": record(
            "Backends", {"chunks": "ChunkRepository", "search": "SearchIndex"}
        ),
        "retrieval/module/_foundation.py": "from exactdocs.retrieval.module._backends import"
        " Backends\nfrom exactdocs.retrieval.ports.tracer import SearchTracer\n"
        "class Foundation:\n    backends: Backends\n    tracer: SearchTracer\n",
        "retrieval/module/_searching.py": SEARCHING,
    }
    report = analyze([parse(PurePosixPath("exactdocs") / p, b) for p, b in sources.items()])
    builder = report.builders["exactdocs.retrieval.module._searching.Searches.build"]
    read = {f"exactdocs.retrieval.ports.{name}" for name in SEARCH_PORTS}
    assert read <= set(builder.origins)
    assert set(builder.field_origins) == read | {"exactdocs.retrieval.module._backends"}
    assert len(builder.origins) == 15


def test_searches_build_counts_the_modules_of_the_eleven_ports_it_reads() -> None:
    modules = read_sources()
    index = Index(modules)
    ports = {
        index.owner(index.resolve(f"exactdocs.retrieval.ports.driven.{name}"))
        for name in SEARCH_PORTS.values()
    }
    assert all(m.startswith("exactdocs.retrieval.ports.driven") for m in ports), ports
    builder = analyze(modules).builders["exactdocs.retrieval.module._searching.Searches.build"]
    assert ports <= set(builder.origins), sorted(ports - set(builder.origins))
    assert ports <= set(builder.field_origins)
