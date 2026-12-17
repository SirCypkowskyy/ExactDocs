"""``exactdocs sources export``: a sources file from the instance's libraries (#701)."""

import asyncio
import io
import json
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx2
import jsonschema
import pytest
import yaml
from pydantic import SecretStr

from exactdocs.bootstrap.cli import commands
from exactdocs.bootstrap.cli.client import ApiClient
from exactdocs.bootstrap.cli.constants import EXIT_USAGE
from exactdocs.bootstrap.cli.library import (
    UsageError,
    exit_code,
    export_sources,
    plan_sources,
    source_entry,
    sources_document,
    unfinished_note,
)
from exactdocs.bootstrap.cli.library._sources import export as source_export
from exactdocs.bootstrap.cli.library._sources.export import _write_stdout
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.dtos import CreateFirstAdminCommand
from fixture_repo import DocsRepo
from local_commands import LOCAL_COMMANDS

HORSE = "correct horse battery staple"
SCHEMA = json.loads(
    (Path(__file__).parents[4] / "docs/schemas/exactdocs.sources.schema.json").read_text("utf-8")
)
SHA = "0123456789abcdef0123456789abcdef01234567"
OFF = {"enabled": False, "tag_pattern": None, "keep_last": 5, "interval_minutes": 60}


def _version(ref: str, *, origin: str = "manual", default: bool = False) -> dict[str, Any]:
    return {"ref": ref, "kind": "tag", "origin": origin, "is_default": default}


def _detail(**fields: Any) -> dict[str, Any]:
    """``GET /libraries/{owner}/{repo}`` of a library added by hand, with ``fields`` changed."""
    return {
        "id": "/acme/payments",
        "title": "Payments from the README",
        "description": "From the README.",
        "title_edited": False,
        "description_edited": False,
        "source_url": "https://github.com/acme/payments",
        "settings": {
            "include_paths": ["docs"],
            "exclude_paths": [],
            "tag_rules": [],
            "chunking": {
                "split_level": 3,
                "min_chars": 0,
                "max_chars": 4000,
                "chunker": "markdown",
            },
        },
        "versions": [_version("main", default=True)],
    } | fields


def _schedule(**fields: Any) -> dict[str, Any]:
    return OFF | {"sync_branches": False} | fields


def _document(*details: dict[str, Any], private: bool = False) -> tuple[str, dict[str, Any]]:
    """Render ``details`` (scheduled check off) and check the file against the JSON Schema."""
    text = sources_document([source_entry(d, _schedule(), private=private) for d in details])
    loaded = yaml.safe_load(text)
    jsonschema.validate(loaded, SCHEMA)
    return text, loaded


def test_only_manual_versions_are_declared_the_default_one_first() -> None:
    detail = _detail(
        versions=[
            _version("main"),
            _version("v1.0.0", default=True),
            _version("v2.0.0", origin="auto"),
            _version(SHA),
        ]
    )

    _, loaded = _document(detail)

    assert loaded["libraries"][0]["refs"] == ["v1.0.0", "main", SHA]


def test_every_setting_is_declared_and_the_id_only_when_the_url_does_not_give_it() -> None:
    rules = [{"pattern": "docs/api/**", "tag": "api"}]
    derived = _detail(
        source_url="https://github.com/Acme/Payments.git",
        settings=_detail()["settings"] | {"exclude_paths": ["docs/old"], "tag_rules": rules},
    )
    renamed = _detail(id="/acme/payments-docs")

    _, loaded = _document(derived, renamed)

    first, second = loaded["libraries"]
    assert first == {
        "url": "https://github.com/Acme/Payments.git",
        "refs": ["main"],
        "include_paths": ["docs"],
        "exclude_paths": ["docs/old"],
        "tag_rules": rules,
        "chunking": {"split_level": 3, "min_chars": 0, "max_chars": 4000, "chunker": "markdown"},
        "auto_sync": False,
    }
    assert second["id"] == "/acme/payments-docs"


def test_title_and_description_are_declared_only_when_an_owner_typed_them() -> None:
    typed = _detail(title="Payments", title_edited=True, description="", description_edited=True)

    _, readme = _document(_detail())
    _, owner = _document(typed)

    assert not {"title", "description"} & set(readme["libraries"][0])
    assert (owner["libraries"][0]["title"], owner["libraries"][0]["description"]) == (
        "Payments",
        "",
    )


def test_a_description_on_several_lines_reads_back_as_typed() -> None:
    typed = _detail(description="First.\n\nSecond, after a blank line.", description_edited=True)

    _, loaded = _document(typed)

    assert loaded["libraries"][0]["description"] == "First.\n\nSecond, after a blank line."


def test_the_scheduled_check_is_declared_whole_or_off() -> None:
    on = _schedule(enabled=True, tag_pattern="v*", keep_last=3, sync_branches=True)

    entry = source_entry(_detail(), on, private=False).entry

    assert entry is not None
    assert entry["auto_sync"] == {
        "tag_pattern": "v*",
        "keep_last": 3,
        "interval_minutes": 60,
        "sync_branches": True,
    }


def test_a_private_library_says_it_needs_a_credential_and_holds_none() -> None:
    text, loaded = _document(_detail(), private=True)

    head, _, rest = text.partition("  - url:")
    assert "private" in head.splitlines()[-1]
    assert "credential" in head.splitlines()[-1]
    assert "credential" not in rest
    assert loaded["libraries"][0]["url"] == "https://github.com/acme/payments"


def test_a_library_without_a_manual_version_is_left_out_with_the_reason() -> None:
    only_auto = _detail(id="/acme/auto", versions=[_version("v2.0.0", origin="auto")])

    text, loaded = _document(_detail(), only_auto)

    assert [e.get("id") for e in loaded["libraries"]] == [None]
    assert "/acme/auto" in text
    assert "/acme/auto is not exported: it has only auto versions" in text


def test_what_a_sources_file_cannot_declare_is_left_out_with_the_reason() -> None:
    # A chunking stored before the 8,000-character bound, and a tag that reads as a short SHA.
    chunking = {"split_level": 3, "min_chars": 0, "max_chars": 12000, "chunker": "markdown"}
    detail = _detail(
        settings=_detail()["settings"] | {"chunking": chunking},
        versions=[_version("main", default=True), _version("abc1234")],
    )

    text, loaded = _document(detail)

    entry = loaded["libraries"][0]
    assert "chunking" not in entry
    assert entry["refs"] == ["main"]
    assert "chunking" in text
    assert '"abc1234"' in text


def test_an_entry_keeps_the_default_and_the_newest_manual_versions_and_names_the_rest() -> None:
    versions = [
        _version(f"v1.{n}.0", default=n == 0) | {"imported_at": f"2026-01-01T00:00:{n:02d}"}
        for n in range(60)
    ] + [_version(f"v2.{n}.0") | {"imported_at": f"2026-02-01T00:00:{n:02d}"} for n in range(50)]

    exported = source_entry(_detail(versions=versions), _schedule(), private=False)

    assert exported.entry is not None
    refs = exported.entry["refs"]
    assert len(refs) == 100
    assert refs[0] == "v1.0.0"
    assert {f"v2.{n}.0" for n in range(50)} <= set(refs)
    dropped = [f"v1.{n}.0" for n in range(1, 11)]
    assert not set(dropped) & set(refs)
    assert exported.notes == (
        "has 10 older manual versions left out, as an entry holds at most 100 refs: "
        + ", ".join(f'"{r}"' for r in dropped),
    )
    jsonschema.validate(yaml.safe_load(sources_document([exported])), SCHEMA)


def test_without_a_declarable_default_the_newest_versions_are_kept() -> None:
    # The default is an auto version: no manual ref is kept for being first in the API's order.
    versions = [_version("v999", origin="auto", default=True)] + [
        _version(f"v{n:03d}") | {"imported_at": f"2026-01-01T00:{n // 60:02d}:{n % 60:02d}"}
        for n in range(102)
    ]

    exported = source_entry(_detail(versions=versions), _schedule(), private=False)

    assert exported.entry is not None
    assert exported.entry["refs"] == [f"v{n:03d}" for n in range(2, 102)]
    assert exported.notes[0].endswith('refs: "v000", "v001"')


def _jobs(*refs: str, total: int | None = None) -> dict[str, Any]:
    return {"jobs": [{"version": r} for r in refs], "total": len(refs) if total is None else total}


def test_an_import_refreshing_a_declared_ref_is_no_reason_for_a_note() -> None:
    exported = source_entry(_detail(), _schedule(), private=False)  # declares main

    assert unfinished_note(exported, _jobs()) is None
    assert unfinished_note(exported, _jobs("main")) is None
    assert unfinished_note(exported, _jobs("v2.0.0", "main")) == (
        'has 2 imports queued or running, adding "v2.0.0": the versions they add may not be in '
        "this file; export again once they finish"
    )
    assert unfinished_note(exported, _jobs("main", total=30)) == (
        "has 30 imports queued or running: the versions they add may not be in this file; "
        "export again once they finish"
    )


@pytest.mark.parametrize(
    ("detail", "reason"),
    [
        (_detail(versions=[]), "it has no version yet (its first import is queued, running"),
        (_detail(versions=[_version("abc1234")]), "refuses every one of its manual versions"),
        (_detail(source_url="https://github.com/a/" + "x" * 2100), "refuses its url: String"),
    ],
)
def test_a_library_that_cannot_be_declared_says_why(detail: dict[str, Any], reason: str) -> None:
    exported = source_entry(detail, _schedule(), private=False)

    assert exported.entry is None
    assert reason in exported.notes[-1]


def test_a_refused_version_is_left_out_with_the_actual_reason() -> None:
    long_branch = "b/" + "x" * 300
    detail = _detail(versions=[_version("main", default=True), _version(long_branch)])

    exported = source_entry(detail, _schedule(), private=False)

    assert exported.entry is not None
    assert exported.entry["refs"] == ["main"]
    assert "at most 255 characters" in exported.notes[0]
    assert "short commit SHA" not in exported.notes[0]


def test_a_pinned_default_version_is_noted_to_pin_again() -> None:
    detail = _detail(default_pinned=True, default_version="main")

    exported = source_entry(detail, _schedule(), private=False)

    assert exported.notes == (
        (
            'has its default version pinned to "main", which a sources file does not manage: '
            "pin it again after `exactdocs sources apply`"
        ),
    )


def test_text_a_yaml_1_2_reader_would_take_for_a_number_is_quoted() -> None:
    refs = ["1e3", "0o17", "0x1F", "1.10", ".inf", "null", "v1e3"]
    detail = _detail(versions=[_version(r, default=r == "1e3") for r in refs])

    text, loaded = _document(detail)

    assert loaded["libraries"][0]["refs"] == refs
    for ref in refs[:-1]:
        assert f"- '{ref}'" in text
    assert "- v1e3" in text


def test_stdout_gets_utf_8_whatever_its_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = io.BytesIO()
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(raw, encoding="ascii"))

    _write_stdout("title: Zürich ✓\n")

    assert raw.getvalue().decode("utf-8") == "title: Zürich ✓\n"


def test_the_file_is_sorted_by_id_and_refs_stay_text() -> None:
    later = _detail(id="/zeta/docs", versions=[_version("2.1", default=True)])
    earlier = _detail(id="/Alpha/docs", versions=[_version("on", default=True)])

    text, loaded = _document(later, earlier)

    assert [e["id"] for e in loaded["libraries"]] == ["/Alpha/docs", "/zeta/docs"]
    assert [e["refs"] for e in loaded["libraries"]] == [["on"], ["2.1"]]
    assert text.startswith("# yaml-language-server: $schema=")


def test_an_instance_without_libraries_exports_an_empty_list() -> None:
    loaded = yaml.safe_load(sources_document([]))

    jsonschema.validate(loaded, SCHEMA)
    assert loaded == {"version": 1, "libraries": []}


def test_the_command_is_remote_and_parses() -> None:
    assert "sources export" not in LOCAL_COMMANDS
    commands.app.parse_args(
        ["sources", "export", "--output", "f.yaml", "--force"], exit_on_error=False
    )


# --- against the app ---------------------------------------------------------------------------


@pytest.fixture
async def api() -> AsyncIterator[ApiClient]:
    container = Container.build(Settings())
    async with container.running():
        await container.identity.create_first_admin(
            CreateFirstAdminCommand(username="ada", password=SecretStr(HORSE))
        )
        transport = httpx2.ASGITransport(app=create_app(container))
        async with ApiClient("http://localhost", transport=transport) as client:
            await client.sign_in("ada", HORSE)
            yield client


async def _added(api: ApiClient, body: dict[str, Any]) -> None:
    """Add a library and wait for its first import."""
    job_id = (await api.request("POST", "/libraries", json=body))["job_id"]
    for _ in range(3000):
        job = await api.request("GET", f"/jobs/{job_id}")
        if job["state"] in {"succeeded", "failed"}:
            assert job["state"] == "succeeded", job
            return
        await asyncio.sleep(0.02)
    raise AssertionError(job_id)


async def test_the_exported_file_plans_no_change_and_holds_no_credential(
    api: ApiClient, docs_repo: DocsRepo, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    await _added(api, {"url": docs_repo.file_url, "library_id": "/fixture/public", "ref": "main"})
    await _added(
        api,
        {
            "url": docs_repo.private_url,
            "library_id": "/fixture/private",
            "ref": "v1.3.0",
            "include_paths": ["docs/"],
            "credential": {"kind": "token", "token": docs_repo.token},
        },
    )
    await api.request("PATCH", "/libraries/fixture/private", json={"description": "Ours."})
    path = tmp_path / "exported.yaml"

    await export_sources(api, output=str(path), force=False)
    written = path.read_text(encoding="utf-8")
    reported = capsys.readouterr()
    await plan_sources(api, str(path), prune=False, as_json=True)
    plan = json.loads(capsys.readouterr().out)

    assert docs_repo.token not in written
    jsonschema.validate(yaml.safe_load(written), SCHEMA)
    assert "# /fixture/private is private" in written
    assert reported.out == f"Wrote 2 of 2 libraries to {path}.\n"
    assert "/fixture/private is private" in reported.err
    assert (plan["changes"], plan["update"], plan["create"]) == (False, [], [])
    assert plan["unchanged"] == ["/fixture/private", "/fixture/public"]


async def test_more_libraries_than_a_file_declares_is_refused_and_nothing_is_written(
    api: ApiClient, docs_repo: DocsRepo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _added(api, {"url": docs_repo.file_url, "library_id": "/fixture/one", "ref": "main"})
    await _added(api, {"url": docs_repo.file_url, "library_id": "/fixture/two", "ref": "main"})
    monkeypatch.setattr(source_export, "MAX_SOURCES", 1)
    path = tmp_path / "exported.yaml"

    with pytest.raises(
        UsageError, match="2 libraries to export, but a sources file declares at most 1"
    ):
        await export_sources(api, output=str(path), force=False)

    assert not path.exists()


@pytest.fixture
async def idle_api() -> AsyncIterator[ApiClient]:
    """An instance whose jobs never run: an added library's import stays queued."""
    container = Container.build(Settings())
    async with container.running(jobs=False):
        await container.identity.create_first_admin(
            CreateFirstAdminCommand(username="ada", password=SecretStr(HORSE))
        )
        transport = httpx2.ASGITransport(app=create_app(container))
        async with ApiClient("http://localhost", transport=transport) as client:
            await client.sign_in("ada", HORSE)
            yield client


async def test_a_queued_import_is_noted_as_missing_from_the_file(
    idle_api: ApiClient, docs_repo: DocsRepo, capsys: pytest.CaptureFixture[str]
) -> None:
    body = {"url": docs_repo.file_url, "library_id": "/fixture/queued", "ref": "main"}
    await idle_api.request("POST", "/libraries", json=body)

    await export_sources(idle_api, output=None, force=False)

    captured = capsys.readouterr()
    assert yaml.safe_load(captured.out)["libraries"] == []
    assert "# /fixture/queued is not exported: it has no version yet" in captured.out
    assert '# /fixture/queued has 1 import queued or running, adding "main"' in captured.out
    assert '/fixture/queued has 1 import queued or running, adding "main"' in captured.err


async def test_output_refuses_an_existing_file_unless_forced(
    api: ApiClient, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "exactdocs.sources.yaml"
    path.write_text("kept\n", encoding="utf-8")

    with pytest.raises(UsageError, match="--force") as refused:
        await export_sources(api, output=str(path), force=False)
    kept = path.read_text(encoding="utf-8")
    await export_sources(api, output=str(path), force=True)
    capsys.readouterr()
    await export_sources(api, output=None, force=False)

    assert (exit_code(refused.value), kept) == (EXIT_USAGE, "kept\n")
    assert yaml.safe_load(path.read_text(encoding="utf-8")) == {"version": 1, "libraries": []}
    assert yaml.safe_load(capsys.readouterr().out) == {"version": 1, "libraries": []}
