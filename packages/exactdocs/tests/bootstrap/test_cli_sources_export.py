"""``exactdocs sources export``: a sources file from the instance's libraries (#701)."""

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx2
import jsonschema
import pytest
import yaml
from pydantic import SecretStr

from exactdocs.bootstrap import cli
from exactdocs.bootstrap.cli_library import (
    UsageError,
    exit_code,
    export_sources,
    plan_sources,
    source_entry,
    sources_document,
)
from exactdocs.bootstrap.client import ApiClient
from exactdocs.bootstrap.constants import EXIT_USAGE, LOCAL_COMMANDS
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.dtos import CreateFirstAdminCommand
from fixture_repo import DocsRepo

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
    assert "no manual version" in text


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
    cli.app.parse_args(["sources", "export", "--output", "f.yaml", "--force"], exit_on_error=False)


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
