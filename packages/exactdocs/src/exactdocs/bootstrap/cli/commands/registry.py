"""Register CLI groups and lazy handlers in diagnostic display order."""

from cyclopts import App

from exactdocs import __version__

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
    help="Sign in to an instance and store the server URL and an API token for the other commands.",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.auth:logout",
    help="Forget the stored credentials (the token stays valid until revoked in the web UI).",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.catalog:add",
    help="Add a library from a git repository and queue its import.",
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
    help="Cancel a queued or running job (needs the contributor role on its library).",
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
    help="Write the instance's libraries as a sources file that plans no change against it.",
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
    help="Rebuild the search index from the stored chunks; a running server keeps answering.",
)

index = App(
    name="index",
    help="External search and vector indexes (local: reads this server's settings and database).",
)

app.command(index)
index.command(
    "exactdocs.bootstrap.cli.commands.local.indexes:index_check",
    help="Compare the external search and vector backends with the stored chunks; list the drift.",
    name="check",
)
index.command(
    "exactdocs.bootstrap.cli.commands.local.indexes:index_rebuild",
    help="Write the stored chunks and vectors to the external backends "
    "again; a server keeps serving.",
    name="rebuild",
)

ai = App(name="ai", help="AI providers and model roles (local: reads this server's settings).")

app.command(ai)
ai.command(
    "exactdocs.bootstrap.cli.commands.local.ai:ai_check",
    help="Make one minimal call per configured model role and report "
    "latency, model and dimensions.",
    name="check",
)
ai.command(
    "exactdocs.bootstrap.cli.commands.local.ai:ai_estimate",
    help="Print what embedding every version not embedded yet would "
    "send and cost, before it starts.",
    name="estimate",
)

ai_modes = App(
    name="modes",
    help="Which retrieval modes each account role and group may use (local: opens the database).",
)

ai.command(ai_modes)
ai_modes.command(
    "exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_list",
    help="Print each mode's state on this instance and the mode rules in force.",
    name="list",
)
ai_modes.command(
    "exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_allow",
    help="Set the modes the accounts of a role, or the members of a group, may use.",
    name="allow",
    usage="Usage: exactdocs ai modes allow [OPTIONS] MODE...",
)
ai_modes.command(
    "exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_reset",
    help="Remove the mode rule of a role or a group, so it no longer limits anyone.",
    name="reset",
)

models = App(
    name="models",
    help="Local models (exactdocs[local]): fetched once by `pull`, never at run time.",
)

app.command(models)
models.command(
    "exactdocs.bootstrap.cli.commands.local.models:models_pull",
    help="Download local models from the Hugging Face Hub into EXACTDOCS_MODELS_DIR.",
    name="pull",
    usage="Usage: exactdocs models pull [MODEL...]",
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.storage:backup",
    help="Write a consistent backup of the instance while the server keeps serving.",
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.storage:restore",
    help="Restore a backup into an empty data directory, migrating it to this version.",
)
app.command(
    "exactdocs.bootstrap.cli.commands.local.storage:move_to_postgresql",
    help="Copy this SQLite instance into an empty PostgreSQL database; nothing is imported again.",
)
