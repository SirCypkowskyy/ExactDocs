"""Steps for the mode rules and an account's own mode (#731), through the REST API and MCP.

The operator is the demo admin; every other request carries one person's session or API token
(``library_roles_steps``). Model roles and the hybrid pipeline are the stand-ins of
``retrieval_mode_steps``: these scenarios are about which mode a search may run, not what it finds.
"""

import json
import sqlite3
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from typing import Any

from behave import given, then, when
from behave.runner import Context

from exactdocs.bootstrap.cli.constants import DATABASE_MEMBER
from exactdocs.retrieval.models import RetrievalMode
from steps import library_roles_steps as roles
from steps.http_steps import DEMO_COOKIE

LIBRARY = "/fixture/docs-repo"
SEARCH = f"/api/v1/libraries{LIBRARY}/search"
OWN = "/api/v1/account/retrieval"
RULES = "/api/v1/ai/mode-rules"
REPOSITORY = Path(__file__).resolve().parents[4]
HELP = REPOSITORY / "web" / "src" / "shared" / "lib" / "retrieval-mode-help.json"
PARTS = ("name", "does", "helps", "costs", "benchmark")


def _allow(context: Context, kind: str, subject: str, modes: list[str]) -> None:
    saved = roles.send_as(
        context,
        "PUT",
        RULES,
        session=DEMO_COOKIE,
        json={"kind": kind, "subject": subject, "modes": modes},
    )
    assert saved.status_code == HTTPStatus.OK, saved.text


@given('the group "{group}" may use "{mode}" only')
def step_group_rule(context: Context, group: str, mode: str) -> None:
    _allow(context, "group", group, [mode])


@given('the role "{role}" may use "{first}" and "{second}"')
def step_role_rule(context: Context, role: str, first: str, second: str) -> None:
    _allow(context, "role", role, [first, second])


@given('"{username}" is a member of the group "{group}" and a viewer of the library')
def step_member(context: Context, username: str, group: str) -> None:
    roles.step_viewer(context, username, LIBRARY)
    # Groups come from an identity provider; here the stored membership is written directly.
    with closing(sqlite3.connect(context.settings.data_dir / DATABASE_MEMBER)) as database:
        database.execute(
            "INSERT INTO identity_account_groups (account_id, name) VALUES (?, ?)",
            (roles.get_person(context, username)["id"], group),
        )
        database.commit()


@when('"{username}"\'s token searches with mode "{mode}" over REST and over MCP')
def step_token_asks(context: Context, username: str, mode: str) -> None:
    token = roles.get_person(context, username)["token"]
    context.response = roles.send_as(
        context, "GET", SEARCH, token=token, params={"q": "retry_policy", "mode": mode}
    )
    arguments = {"library": LIBRARY, "query": "retry_policy", "mode": mode}
    context.tool_result = roles.call_tool(context, username, "search_docs", arguments)


@then('both searches are refused, naming "{allowed}" as the modes the account may use')
def step_refused(context: Context, allowed: str) -> None:
    assert context.response.status_code == HTTPStatus.FORBIDDEN, context.response.text
    body = context.response.json()
    assert body["error"] == "mode_not_allowed", body
    said = f"not allowed for your account; allowed modes: {allowed}."
    assert said in body["detail"], body
    assert context.tool_result["isError"], context.tool_result
    assert said in json.dumps(context.tool_result), context.tool_result


def _searches(context: Context, username: str) -> list[dict[str, Any]]:
    """The same search with the person's session (the web UI) and with their API token."""
    person = roles.get_person(context, username)
    found = []
    for credential in ({"session": person["session"]}, {"token": person["token"]}):
        answer = roles.send_as(context, "GET", SEARCH, params={"q": "retry_policy"}, **credential)
        assert answer.status_code == HTTPStatus.OK, answer.text
        found.append(answer.json())
    return found


@then('"{username}"\'s search without a mode runs "{mode}", the library\'s mode not being allowed')
def step_falls_back(context: Context, username: str, mode: str) -> None:
    for body in _searches(context, username):
        ran = body["retrieval"]
        assert (ran["mode"], ran["fallback_reason"]) == (mode, "mode_not_allowed"), body
        assert (ran["source"], ran["wanted"]) == ("library", "hybrid"), body


@then('the mode argument of "{username}"\'s search tools names "{mode}" only')
def step_mode_argument(context: Context, username: str, mode: str) -> None:
    listed = roles.send_as(
        context,
        "POST",
        "/mcp",
        token=roles.get_person(context, username)["token"],
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers=roles.MCP_HEADERS,
    )
    assert listed.status_code == HTTPStatus.OK, listed.text
    payload = next(
        (line[5:] for line in listed.text.splitlines() if line.startswith("data:")), listed.text
    )
    tools = {tool["name"]: tool for tool in json.loads(payload)["result"]["tools"]}
    said = tools["search_docs"]["inputSchema"]["properties"]["mode"]["description"]
    assert f"'{mode}':" in said, said
    assert all(f"'{other.value}':" not in said for other in RetrievalMode if other != mode), said


@when('"{username}" sets "{mode}" as the mode in the account settings')
def step_set_own(context: Context, username: str, mode: str) -> None:
    session = roles.get_person(context, username)["session"]
    context.response = roles.send_as(context, "PUT", OWN, session=session, json={"mode": mode})
    assert context.response.status_code == HTTPStatus.OK, context.response.text
    assert context.response.json()["mode"] == mode, context.response.text


@then('"{username}"\'s searches without a mode run "{mode}" in the web UI and through a token')
def step_own_mode_answers(context: Context, username: str, mode: str) -> None:
    for body in _searches(context, username):
        assert (body["retrieval"]["mode"], body["retrieval"].get("fallback_reason")) == (
            mode,
            None,
        ), body


@then('"{username}" cannot set "{mode}", which the account may not use')
def step_cannot_set(context: Context, username: str, mode: str) -> None:
    session = roles.get_person(context, username)["session"]
    refused = roles.send_as(context, "PUT", OWN, session=session, json={"mode": mode})
    assert (refused.status_code, refused.json()["error"]) == (403, "mode_not_allowed"), refused.text
    shown = roles.send_as(context, "GET", OWN, session=session).json()
    assert shown["limited"], shown
    assert [m["mode"] for m in shown["modes"] if m["allowed"]] == ["bm25", "hybrid"], shown


@when('"{username}" and the operator open every mode setting')
def step_open_settings(context: Context, username: str) -> None:
    session = roles.get_person(context, username)["session"]
    opened = [
        roles.send_as(context, "GET", OWN, session=session),  # the account's own
        roles.send_as(context, "GET", f"/api/v1/libraries{LIBRARY}/retrieval", session=DEMO_COOKIE),
        roles.send_as(context, "GET", RULES, session=DEMO_COOKIE),  # the instance's and the rules'
    ]
    for answer in opened:
        assert answer.status_code == HTTPStatus.OK, answer.text
    context.mode_settings = [
        {status["mode"]: status for status in answer.json()["modes"]} for answer in opened
    ]


@then('each shows "{mode}" as the only mode that can run')
def step_only_mode(context: Context, mode: str) -> None:
    for modes in context.mode_settings:
        assert [name for name, status in modes.items() if status["available"]] == [mode], modes


@then(
    '"vector" and "hybrid" need the "{embedding}" role, "agentic" the "{llm}" role and '
    '"hybrid_hyde" both'
)
def step_needs(context: Context, embedding: str, llm: str) -> None:
    for modes in context.mode_settings:
        needs = {name: status["missing_roles"] for name, status in modes.items()}
        assert needs == {
            "bm25": [],
            "vector": [embedding],
            "hybrid": [embedding],
            "hybrid_hyde": [embedding, llm],
            "agentic": [llm],
        }, needs


@when("someone opens a mode setting in the web UI")
def step_open_help(context: Context) -> None:
    # Every mode picker of the web UI shows these texts, and nothing else explains a mode.
    context.mode_help = json.loads(HELP.read_text(encoding="utf-8"))


@then(
    "each mode is explained in every language: what it does, when it helps, what it costs and "
    "what the benchmark recommends"
)
def step_explained(context: Context) -> None:
    languages = context.mode_help["languages"]
    assert set(languages) == {"en", "pl"}, sorted(languages)
    for language, modes in languages.items():
        assert list(modes) == [mode.value for mode in RetrievalMode], (language, list(modes))
        for mode, texts in modes.items():
            assert list(texts) == list(PARTS), (language, mode, list(texts))
            assert all(text.strip() for text in texts.values()), (language, mode)


@then("every explanation links to a page of the documentation that exists")
def step_links(context: Context) -> None:
    links = context.mode_help["guides"]
    assert links, links
    for guide in links.values():
        page = REPOSITORY / "docs" / guide.split("#")[0].strip("/")
        assert page.with_suffix(".md").is_file() or (page / "index.md").is_file(), guide
