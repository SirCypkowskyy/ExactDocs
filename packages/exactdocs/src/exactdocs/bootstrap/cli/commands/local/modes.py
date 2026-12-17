"""Modes commands."""

import sys
from typing import Annotated

from cyclopts import App, Parameter
from pydantic import ValidationError

from exactdocs.bootstrap.cli.commands.local.models import ai
from exactdocs.bootstrap.cli.commands.runtime import build_container, run_local
from exactdocs.bootstrap.settings import Settings
from exactdocs.retrieval.dtos import (
    ListModeRulesQuery,
    ModeRuleOut,
    ModeRulesOut,
    RemoveModeRuleCommand,
    SaveModeRuleCommand,
)
from exactdocs.retrieval.models import ModeRuleKind, RetrievalMode

ai_modes = App(
    name="modes",
    help="Which retrieval modes each account role and group may use (local: opens the database).",
)
ai.command(ai_modes)

ModeRole = Annotated[
    str | None, Parameter(name="--role", help="The account role the rule is for: admin or user.")
]
ModeGroup = Annotated[
    str | None,
    Parameter(
        name="--group",
        help="The group the rule is for, named as ExactDocs stores it (with the provider's "
        "group_prefix, as on a library's sharing page).",
    ),
]


def _mode_subject(role: str | None, group: str | None) -> tuple[ModeRuleKind, str]:
    """Read whom a mode rule is for from `--role` or `--group`.

    Args:
        role: The `--role` flag.
        group: The `--group` flag.

    Returns:
        The kind and the role or group.

    Raises:
        SystemExit: Neither or both were given.
    """
    if (role is None) == (group is None):
        message = "exactdocs: name one of --role (admin or user) or --group"
        raise SystemExit(message)
    return (ModeRuleKind.ROLE, role) if role is not None else (ModeRuleKind.GROUP, group or "")


@ai_modes.command(name="list")
def ai_modes_list() -> None:
    """Print each mode's state on this instance and the mode rules in force.

    Local: reads this server's settings and database, so run it where the server runs. An
    account that no rule matches may use every mode; one that rules match may use what its
    role's and its groups' rules list, together, and always bm25.
    """
    found = run_local(_mode_rules(Settings()))
    for status in found.modes:
        needs = f" (needs the {' and '.join(status.missing_roles)} role)"
        note = "" if status.available else needs if status.missing_roles else " (cannot run now)"
        sys.stdout.write(
            f"{status.mode.value}: {'available' if status.available else 'off'}{note}\n"
        )
    if not found.rules:
        sys.stdout.write("No mode rule: every account may use every mode.\n")
    for rule in found.rules:
        origin = "  (configuration file)" if rule.configured else ""
        sys.stdout.write(
            f"{rule.kind.value} {rule.subject}: {', '.join(m.value for m in rule.modes)}{origin}\n"
        )


@ai_modes.command(name="allow", usage="Usage: exactdocs ai modes allow [OPTIONS] MODE...")
def ai_modes_allow(
    *mode: Annotated[
        str,
        Parameter(name="MODE", help="bm25, vector, hybrid, hybrid_hyde or agentic; one or more."),
    ],
    role: ModeRole = None,
    group: ModeGroup = None,
) -> None:
    """Set the modes the accounts of a role, or the members of a group, may use.

    Replaces the role's or the group's rule and applies from the next search: a call that names
    another mode is refused, and a default the account may not use falls back. bm25 is always
    allowed. Local: opens the database in the data directory, so run it where the server runs.

    Args:
        mode: The modes allowed.
        role: The account role the rule is for.
        group: The group the rule is for.

    Raises:
        SystemExit: No mode, an unknown one, or not exactly one of `--role` and `--group`.
    """
    kind, subject = _mode_subject(role, group)
    try:
        command = SaveModeRuleCommand(kind=kind, subject=subject, modes=list(mode))
    except ValidationError:
        message = f"exactdocs: name at least one mode of: {', '.join(RetrievalMode)}"
        raise SystemExit(message) from None
    saved = run_local(_save_mode_rule(Settings(), command))
    modes = ", ".join(m.value for m in saved.modes)
    sys.stdout.write(f"The {kind.value} {subject!r} may use: {modes}.\n")


@ai_modes.command(name="reset")
def ai_modes_reset(*, role: ModeRole = None, group: ModeGroup = None) -> None:
    """Remove the mode rule of a role or a group, so it no longer limits anyone.

    Local: opens the database in the data directory, so run it where the server runs.

    Args:
        role: The account role whose rule goes.
        group: The group whose rule goes.
    """
    kind, subject = _mode_subject(role, group)
    run_local(_remove_mode_rule(Settings(), RemoveModeRuleCommand(kind=kind, subject=subject)))
    sys.stdout.write(f"Removed the mode rule of the {kind.value} {subject!r}.\n")


async def _mode_rules(settings: Settings) -> ModeRulesOut:
    """Read the mode rules from the local database.

    Args:
        settings: The server's settings.

    Returns:
        The rules and each mode's state.
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # migrates first, as `serve` would
        return await container.retrieval.list_mode_rules(ListModeRulesQuery())


async def _save_mode_rule(settings: Settings, command: SaveModeRuleCommand) -> ModeRuleOut:
    """Store a mode rule in the local database.

    Args:
        settings: The server's settings.
        command: The role or group, and its modes.

    Returns:
        The rule stored.
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # the server runs the jobs
        return await container.retrieval.save_mode_rule(command)


async def _remove_mode_rule(settings: Settings, command: RemoveModeRuleCommand) -> None:
    """Remove a mode rule from the local database.

    Args:
        settings: The server's settings.
        command: The role or the group.
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # the server runs the jobs
        await container.retrieval.remove_mode_rule(command)
