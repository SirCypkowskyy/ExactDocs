"""Fixtures for builder-origins: which helpers of its own module a builder is charged for."""

from pathlib import PurePosixPath

import pytest

from archcheck import parse
from archcheck.report import analyze

HEAD = "from exactdocs.catalog import a, b, c\nfrom .wiring import far\n"
W = "class W:\n    def read(self): return a.S()\n"
"""A class whose method reaches one module."""
OTHERS = {
    **{f"catalog/{name}.py": "" for name in "abc"},
    "bootstrap/wiring.py": "from exactdocs.catalog import c\ndef far(): return c.S()",
}


def inventory(code: str, **files: str):
    sources = {"bootstrap/assembly.py": code, **files}
    return analyze(
        [parse(PurePosixPath("exactdocs") / path, body) for path, body in sources.items()]
    )


def origins(code: str, name: str = "build") -> tuple[str, str]:
    """Initials of the catalog modules a builder names itself, then of all it reaches."""
    builder = inventory(HEAD + code, **OTHERS).builders[f"exactdocs.bootstrap.assembly.{name}"]
    direct, expanded = (
        "".join(sorted(m[-1] for m in found if ".catalog." in m))
        for found in (builder.origins, builder.expanded_origins)
    )
    return direct, expanded


def test_a_sixteenth_dependency_behind_an_existing_helper_crosses_the_limit() -> None:
    modules = {f"catalog/source{i}.py": "class Service: ..." for i in range(16)}
    imports = "\n".join(
        f"from exactdocs.catalog.source{i} import Service as S{i}" for i in range(16)
    )
    direct = ", ".join(f"S{i}()" for i in range(14))
    code = f"""{imports}
def build():
    return assemble({direct}, _last())
def _last():
    return S14()
"""
    before = inventory(code, **modules)
    after = inventory(code.replace("return S14()", "return combine(S14(), S15())"), **modules)
    assert not [d for d in before.diagnostics if d.rule == "builder-origins"]
    found = [d for d in after.diagnostics if d.rule == "builder-origins"]
    assert [(d.symbol, d.value, d.line) for d in found] == [("build", 16, 17)]
    assert "16 modules, 14 of them in its own body" in found[0].message
    assert found[0].message.endswith("exactdocs.catalog.source14, exactdocs.catalog.source15")
    builder = after.builders["exactdocs.bootstrap.assembly.build"]
    assert len(builder.origins) == 14
    assert builder.expanded_origins == sorted(f"exactdocs.catalog.source{i}" for i in range(16))


@pytest.mark.parametrize(
    "code",
    [
        "def build(): return _h()\ndef _h(): return a.S()",
        "def build(): return helper()\ndef helper(): return a.S()",
        "def build(): return register(_h)\ndef _h(): return a.S()",
        "def build():\n    make = _h\n    return make()\ndef _h(): return a.S()",
        "def _h(): return a.S()\nmake = _h\ndef build(): return make()",
        "def build(): return (await _h()).value\nasync def _h(): return a.S()",
        "def build(): return _h()['key']\ndef _h(): return {'key': a.S()}",
        "def build(): return _one()\ndef _one(): return _two()\ndef _two(): return a.S()",
        "def build():\n    def inner(): return _h()\n    return inner\ndef _h(): return a.S()",
        W + "def build(): return W().read()",
        W + "def build():\n    w = W()\n    return w.read()",
        W + "w = W()\ndef build(): return w.read()",
        "class W:\n    @staticmethod\n    def read(): return a.S()\ndef build(): return W.read()",
        W + "def build(): return W().read().rows",
        # A method reads the names around its class, not the methods beside it.
        "class V:\n    def _h(self): b.S()\n    def build(self): _h()\ndef _h(): a.S()",
    ],
)
def test_a_dependency_stays_on_the_builder_however_the_helper_is_reached(code: str) -> None:
    assert origins(code, "V.build" if "class V" in code else "build") == ("", "a")


@pytest.mark.parametrize(
    ("receiver", "decorator"), [("self", ""), ("cls", "@classmethod"), ("this", "")]
)
def test_private_methods_are_followed_through_the_receiver(receiver: str, decorator: str) -> None:
    code = f"""class Container:
    {decorator}
    def build({receiver}):
        return {receiver}._read(), {receiver}._write()
    def _read({receiver}):
        return a.S(), {receiver}._shared()
    def _write({receiver}):
        return b.S(), {receiver}._shared()
    def _shared({receiver}):
        return c.S()
    def unused({receiver}):
        return far()
"""
    assert origins(code, "Container.build") == ("", "abc")
    assert origins(code, "Container._read") == ("a", "ac")


def test_cycles_terminate_and_shared_origins_count_once() -> None:
    code = """def build(): return a.S(), _one(), _two(), build()
def _one(): return a.S(), b.S(), _two()
def _two(): return b.S(), c.S(), _one(), _two()
"""
    assert origins(code) == ("a", "abc")
    assert origins(code, "_one") == ("ab", "abc")
    assert origins(code, "_two") == ("bc", "abc")


@pytest.mark.parametrize(
    "code",
    [
        # Nothing names the helper, or something else carries its name.
        "def build(): return 1\ndef _h(): return a.S()",
        "def build(_h): return _h()\ndef _h(): return a.S()",
        "def build():\n    for _h in items: _h()\ndef _h(): return a.S()",
        "def build(): return [_h() for _h in items]\ndef _h(): return a.S()",
        "def build():\n    with open() as _h: _h()\ndef _h(): return a.S()",
        "def build():\n    _h = 1\n    return _h\ndef _h(): return a.S()",
        "def build(other): return other._h()\ndef _h(): return a.S()",
        "class W:\n    def _h(self): return a.S()\nclass V:\n    def build(self): return self._h()",
        W + "def build(w):\n    return w.read()",
        W + "    @staticmethod\n    def build(self): self.read()",
        # A name stands for the last value bound above its use.
        W + "def build(w):\n    w.read()\n    w = W()",
        W + "def build():\n    w = W()\n    w = 1\n    w.read()",
    ],
)
def test_a_helper_the_builder_does_not_reach_adds_nothing(code: str) -> None:
    name = "V.build" if "class V" in code else "W.build" if "def build(self)" in code else "build"
    assert origins(code, name) == ("", "")


def test_reading_a_result_does_not_reach_the_helper_that_made_it() -> None:
    code = """def build():
    made = _h()
    def inner(): return made.value, _h().value
    def reader(): return made.value
    return inner, reader
def _h(): return a.S()
"""
    assert origins(code) == ("", "a")
    assert origins(code, "build.inner") == ("", "a")
    assert origins(code, "build.reader") == ("", "")


def test_a_helper_in_another_module_counts_as_that_module_alone() -> None:
    code = "def build(): return far(), _near()\ndef _near(): return a.S()"
    builder = inventory(HEAD + code, **OTHERS).builders["exactdocs.bootstrap.assembly.build"]
    assert builder.origins == ["exactdocs.bootstrap.wiring"]
    assert builder.expanded_origins == ["exactdocs.bootstrap.wiring", "exactdocs.catalog.a"]


def test_a_nested_function_is_part_of_its_builder_and_adds_no_helper_of_its_own() -> None:
    code = """def build():
    def inner(): return a.S()
    class Local:
        def read(self): return b.S()
    return inner(), Local().read()
"""
    assert origins(code) == ("ab", "ab")


@pytest.mark.parametrize(
    "code",
    [
        # The known limits in the rule's docstring.
        W + "def build(settings): return settings.w.read()",
        W + "def make(): return W()\ndef build(): return make().read()",
        "class B:\n    def _h(self): return a.S()\nclass W(B):\n    def build(self): self._h()",
        "class W:\n    def _h(self): return a.S()\n    it = _h\n    def build(self): self.it()",
        "def build(): return getattr(module, '_h')()\ndef _h(): return a.S()",
        W + "def build():\n    with W() as w: w.read()",
        W + "def build():\n    while more:\n        w.read()\n        w = W()",
    ],
)
def test_known_limits_leave_the_dependency_uncounted(code: str) -> None:
    name = "W.build" if "def build(self)" in code else "build"
    assert "a" not in origins(code, name)[1]
