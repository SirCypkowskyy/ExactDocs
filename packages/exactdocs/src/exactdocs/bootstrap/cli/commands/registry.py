"""Register CLI groups and lazy handlers in diagnostic display order."""

from cyclopts import App

from exactdocs import __version__
from exactdocs.bootstrap.cli.commands.constants import (
    ADD_HELP,
    AI_CHECK_HELP,
    AI_ESTIMATE_HELP,
    AI_MODES_ALLOW_HELP,
    AI_MODES_LIST_HELP,
    AI_MODES_RESET_HELP,
    BACKUP_HELP,
    INDEX_CHECK_HELP,
    INDEX_REBUILD_HELP,
    JOBS_CANCEL_HELP,
    LOGIN_HELP,
    MODELS_PULL_HELP,
    MOVE_TO_POSTGRESQL_HELP,
    REINDEX_HELP,
    RESTORE_HELP,
    SOURCES_EXPORT_HELP,
)

app = App(name="exactdocs", version=__version__, help="Version-accurate docs for AI agents.")

admin = App(name="admin", help="Local administration; opens the database directly.")

app.command(admin)

user = App(
    name="user",
    help="Manage local user accounts; opens the database directly (no self-signup exists).",
)

app.command(user)
app.command(
    "exactdocs.bootstrap.cli.commands.local.server:serve",
    help="Run the server: web UI + REST API + MCP over HTTP, or MCP only over stdio.",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.auth:login",
    help=LOGIN_HELP,
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.auth:logout",
    help="Forget the stored credentials (the token stays valid until revoked in the web UI).",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.catalog:add",
    help=ADD_HELP,
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.catalog:libraries",
    help="List the libraries and their versions.",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.catalog:library",
    help="Find the ID of a library by name (like `ctx7 library`); QUERY ranks the matches.",
    usage="Usage: exactdocs library [OPTIONS] NAME [QUERY...]",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.catalog:docs",
    help="Show what an agent gets for a question about a library (like `ctx7 docs`).",
    usage="Usage: exactdocs docs [OPTIONS] LIBRARY-ID QUERY...",
)

version = App(name="version", help="Versions of a library.")

app.command(version)
version.command(
    "exactdocs.bootstrap.cli.commands.remote.versions:version_add",
    help="Import another version (tag, branch or commit) of a library, with its settings.",
    name="add",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.versions:sync",
    help="Re-sync the branch versions of a library; moved tags are re-imported only on --confirm.",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.versions:remove",
    help="Remove a version (/owner/repo/ref) or a whole library (/owner/repo) and its content.",
)

jobs = App(name="jobs", help="Background jobs: imports, syncs, re-processing, embedding.")

app.command(jobs)
jobs.command(
    "exactdocs.bootstrap.cli.commands.remote.jobs:jobs_cancel",
    help=JOBS_CANCEL_HELP,
    name="cancel",
)

sources = App(
    name="sources",
    help="Declare libraries in exactdocs.sources.yaml, review the diff, apply it.",
)

app.command(sources)
sources.command(
    "exactdocs.bootstrap.cli.commands.remote.sources:sources_plan",
    help="Show what applying the sources file would change; the server changes nothing.",
    name="plan",
)
sources.command(
    "exactdocs.bootstrap.cli.commands.remote.sources:sources_apply",
    help="Apply the sources file: create, update and, with --prune, remove libraries.",
    name="apply",
)
sources.command(
    "exactdocs.bootstrap.cli.commands.remote.sources:sources_export",
    help=SOURCES_EXPORT_HELP,
    name="export",
)

tokens = App(name="token", help="API tokens; they need your password, not a token.")

app.command(tokens)
tokens.command(
    "exactdocs.bootstrap.cli.commands.remote.tokens:token_create",
    help="Create an API token and print it once.",
    name="create",
)
tokens.command(
    "exactdocs.bootstrap.cli.commands.remote.tokens:token_list",
    help="List your API tokens.",
    name="list",
)
tokens.command(
    "exactdocs.bootstrap.cli.commands.remote.tokens:token_revoke",
    help="Revoke an API token by its ID (see `token list`).",
    name="revoke",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.configuration:config",
    help="Print a ready-to-paste MCP config for a client, never containing the token unless asked.",
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.skill:skill",
    help="Print the agent usage skill (SKILL.md) to save as "
    "`exactdocs/SKILL.md` in a skills folder.",
)
admin.command(
    "exactdocs.bootstrap.cli.commands.local.accounts:create",
    help="Create the first admin account (only while no account exists).",
)
admin.command(
    "exactdocs.bootstrap.cli.commands.local.accounts:reset_password",
    help="Set a new password for an account and sign it out everywhere (lost-password recovery).",
)
user.command(
    "exactdocs.bootstrap.cli.commands.local.accounts:user_create",
    help="Create a local user account (after the setup; the first account is the admin).",
    name="create",
)
user.command(
    "exactdocs.bootstrap.cli.commands.local.accounts:user_disable",
    help="Disable an account: it cannot sign in, its sessions end and its API tokens are revoked.",
    name="disable",
)
user.command(
    "exactdocs.bootstrap.cli.commands.local.accounts:user_enable",
    help="Let a disabled account sign in again, with its password unchanged.",
    name="enable",
)
user.command(
    "exactdocs.bootstrap.cli.commands.local.accounts:user_reset_password",
    help="Set a new password for an account and sign it out everywhere.",
    name="reset-password",
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.indexes:reindex",
    help=REINDEX_HELP,
)

index = App(
    name="index",
    help="External search and vector indexes (local: reads this server's settings and database).",
)

app.command(index)
index.command(
    "exactdocs.bootstrap.cli.commands.local.indexes:index_check",
    help=INDEX_CHECK_HELP,
    name="check",
)
index.command(
    "exactdocs.bootstrap.cli.commands.local.indexes:index_rebuild",
    help=INDEX_REBUILD_HELP,
    name="rebuild",
)

ai = App(name="ai", help="AI providers and model roles (local: reads this server's settings).")

app.command(ai)
ai.command(
    "exactdocs.bootstrap.cli.commands.local.ai:ai_check",
    help=AI_CHECK_HELP,
    name="check",
)
ai.command(
    "exactdocs.bootstrap.cli.commands.local.ai:ai_estimate",
    help=AI_ESTIMATE_HELP,
    name="estimate",
)

ai_modes = App(
    name="modes",
    help="Which retrieval modes each account role and group may use (local: opens the database).",
)

ai.command(ai_modes)
ai_modes.command(
    "exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_list",
    help=AI_MODES_LIST_HELP,
    name="list",
)
ai_modes.command(
    "exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_allow",
    help=AI_MODES_ALLOW_HELP,
    name="allow",
    usage="Usage: exactdocs ai modes allow [OPTIONS] MODE...",
)
ai_modes.command(
    "exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_reset",
    help=AI_MODES_RESET_HELP,
    name="reset",
)

models = App(
    name="models",
    help="Local models (exactdocs[local]): fetched once by `pull`, never at run time.",
)

app.command(models)
models.command(
    "exactdocs.bootstrap.cli.commands.local.models:models_pull",
    help=MODELS_PULL_HELP,
    name="pull",
    usage="Usage: exactdocs models pull [MODEL...]",
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.storage:backup",
    help=BACKUP_HELP,
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.storage:restore",
    help=RESTORE_HELP,
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.storage:move_to_postgresql",
    help=MOVE_TO_POSTGRESQL_HELP,
)
