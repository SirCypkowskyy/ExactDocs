"""Fixtures for builder-origins: which helpers of its own module a builder is charged for."""

from pathlib import PurePosixPath

import pytest

from archcheck import parse
from archcheck.report import analyze

HEAD = "from exactdocs.catalog import a, b, c\nfrom .wiring import far\n"
H = "def _h(): return a.S()\n"
"""A helper that reaches one module."""
W = "class W:\n    def read(self): return a.S()\n"
"""A class whose method reaches one module."""
MAKE = "    @classmethod\n    def build(cls): return cls()"
"""A class method that builds its own class."""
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
    ("code", "builder"),
    [
        # A helper, whatever it is called and however it is named.
        (H + "def build(): return _h()", "build"),
        ("def build(): return helper()\ndef helper(): return a.S()", "build"),
        (H + "def build(): return register(_h)", "build"),
        (H + "def build():\n    make = _h\n    return make()", "build"),
        (H + "make = _h\ndef build(): return make()", "build"),
        (H + "MADE = _h()\ndef build(): return MADE", "build"),
        ("def build(): return (await _h()).value\nasync def _h(): return a.S()", "build"),
        (H + "def build(): return _h()['key']", "build"),
        (
            H + "def build(): return _one()\ndef _one(): return _two()\ndef _two(): return _h()",
            "build",
        ),
        (H + "def build():\n    def inner(): return _h()\n    return inner", "build"),
        (H + "def build():\n    for _h in items: _h()", "build"),
        # A class of the module stands for its body and every method.
        (W + "def build(): return W().read()", "build"),
        (W + "def build():\n    w = W()\n    return w.read()", "build"),
        (W + "w = W()\ndef build(): return w.read()", "build"),
        (W + "def make(): return W()\ndef build(): return make().read()", "build"),
        (W + "def build():\n    with W() as w: w.read()", "build"),
        (W + "def build(w: W): return w.read()", "build"),
        (W + "def build(w: W | None = None): return w and w.read()", "build"),
        (W + "class V:\n    w: W\n    def build(self): return self.w.read()", "V.build"),
        (W + "class V:\n    w: list[W]\n    def build(self): return self.w[0].read()", "V.build"),
        ("class W:\n    def __init__(self): self.s = a.S()\ndef build(): return W()", "build"),
        ("class W:\n    def __post_init__(self): a.S()\ndef build(): return W()", "build"),
        ("class W:\n    s = a.S()\ndef build(): return W.s", "build"),
        (
            "class W:\n    @staticmethod\n    def read(): return a.S()\ndef build(): W.read()",
            "build",
        ),
        # ``cls(...)`` builds the class, and a method reads the names around its class.
        ("class V:\n    def __init__(self): a.S()\n" + MAKE, "V.build"),
        ("class V:\n    def __post_init__(self): a.S()\n" + MAKE, "V.build"),
        ("class V:\n    def __new__(cls): a.S()\n" + MAKE, "V.build"),
        ("class V:\n    def _h(self): b.S()\n    def build(self): _h()\n" + H, "V.build"),
    ],
)
def test_a_dependency_stays_on_the_builder_however_the_helper_is_reached(
    code: str, builder: str
) -> None:
    assert origins(code, builder) == ("", "a")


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


def test_naming_a_class_charges_its_body_and_every_method() -> None:
    code = """class W:
    s = b.S()
    def read(self): return a.S()
    def other(self): return _far()
def _far(): return c.S()
def build(): return W
"""
    assert origins(code) == ("", "abc")
    assert origins(code, "W.read") == ("a", "a")


def test_cycles_terminate_and_shared_origins_count_once() -> None:
    code = """def build(): return a.S(), _one(), _two(), build()
def _one(): return a.S(), b.S(), _two()
def _two(): return b.S(), c.S(), _one(), _two()
"""
    assert origins(code) == ("a", "abc")
    assert origins(code, "_one") == ("ab", "abc")
    assert origins(code, "_two") == ("bc", "abc")


@pytest.mark.parametrize(
    ("code", "builder"),
    [
        # Nothing names the helper, or something else carries its name.
        (H + "def build(): return 1", "build"),
        (H + "def build(_h): return _h()", "build"),
        (H + "def build(*_h, **options): return _h", "build"),
        (H + "def build(items): return map(lambda _h: _h, items)", "build"),
        (H + "def build():\n    _h = 1\n    return _h", "build"),
        (H + "def build(other): return other._h()", "build"),
        (W + "def build(w): return w.read()", "build"),
        (W + "def build(W): return W().read()", "build"),
        # A receiver names one method or field, not its whole class.
        ("class W:\n    def _h(self): a.S()\nclass V:\n    def build(self): self._h()", "V.build"),
        ("class V:\n    def _h(self): a.S()\n    def build(self): return self", "V.build"),
        ("class V:\n    def _h(self): a.S()\n    def build(self): return self.name", "V.build"),
        (W + "class V:\n    w: W\n    def build(self): return self.other.read()", "V.build"),
        ("class V:\n    def r(self): a.S()\n    @staticmethod\n    def build(v): v.r()", "V.build"),
    ],
)
def test_a_helper_the_builder_does_not_reach_adds_nothing(code: str, builder: str) -> None:
    assert origins(code, builder) == ("", "")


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


def test_a_nested_definition_is_part_of_its_builder_and_adds_no_helper_of_its_own() -> None:
    code = """def build():
    def inner(): return a.S()
    class Local:
        def read(self): return b.S()
    return inner(), Local().read()
"""
    assert origins(code) == ("ab", "ab")


@pytest.mark.parametrize(
    ("code", "builder"),
    [
        # The known limits in the rule's docstring.
        (W + "def build(settings): return settings.w.read()", "build"),
        (W + "def build(w: 'W'): return w.read()", "build"),
        (
            "class B:\n    def _h(self): a.S()\nclass V(B):\n    def build(self): self._h()",
            "V.build",
        ),
        (
            "class V:\n    def _h(self): a.S()\n    it = _h\n    def build(self): self.it()",
            "V.build",
        ),
        (
            W + "class V:\n    def __init__(self): self.w = W()\n"
            "    def build(self): return self.w.read()",
            "V.build",
        ),
        ("MADE = a.S()\ndef build(): return MADE", "build"),
        (H + "def build(): return getattr(module, '_h')()", "build"),
    ],
)
def test_known_limits_leave_the_dependency_uncounted(code: str, builder: str) -> None:
    assert origins(code, builder) == ("", "")
