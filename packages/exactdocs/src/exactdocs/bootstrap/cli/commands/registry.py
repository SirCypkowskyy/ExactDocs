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
app.command("exactdocs.bootstrap.cli.commands.local.server:serve")
app.command("exactdocs.bootstrap.cli.commands.remote.login:login")
app.command("exactdocs.bootstrap.cli.commands.remote.login:logout")
app.command("exactdocs.bootstrap.cli.commands.remote.catalog:add")
app.command("exactdocs.bootstrap.cli.commands.remote.catalog:libraries")
app.command(
    "exactdocs.bootstrap.cli.commands.remote.catalog:library",
    usage="Usage: exactdocs library [OPTIONS] NAME [QUERY...]",
)
app.command(
    "exactdocs.bootstrap.cli.commands.remote.catalog:docs",
    usage="Usage: exactdocs docs [OPTIONS] LIBRARY-ID QUERY...",
)

version = App(name="version", help="Versions of a library.")

app.command(version)
version.command("exactdocs.bootstrap.cli.commands.remote.versions:version_add", name="add")
app.command("exactdocs.bootstrap.cli.commands.remote.versions:sync")
app.command("exactdocs.bootstrap.cli.commands.remote.versions:remove")

jobs = App(name="jobs", help="Background jobs: imports, syncs, re-processing, embedding.")

app.command(jobs)
jobs.command("exactdocs.bootstrap.cli.commands.remote.jobs:jobs_cancel", name="cancel")

sources = App(
    name="sources",
    help="Declare libraries in exactdocs.sources.yaml, review the diff, apply it.",
)

app.command(sources)
sources.command("exactdocs.bootstrap.cli.commands.remote.sources:sources_plan", name="plan")
sources.command("exactdocs.bootstrap.cli.commands.remote.sources:sources_apply", name="apply")
sources.command("exactdocs.bootstrap.cli.commands.remote.sources:sources_export", name="export")

tokens = App(name="token", help="API tokens; they need your password, not a token.")

app.command(tokens)
tokens.command("exactdocs.bootstrap.cli.commands.remote.tokens:token_create", name="create")
tokens.command("exactdocs.bootstrap.cli.commands.remote.tokens:token_list", name="list")
tokens.command("exactdocs.bootstrap.cli.commands.remote.tokens:token_revoke", name="revoke")
app.command("exactdocs.bootstrap.cli.commands.remote.configuration:config")
app.command("exactdocs.bootstrap.cli.commands.local.skill:skill")
admin.command("exactdocs.bootstrap.cli.commands.local.accounts:create")
admin.command("exactdocs.bootstrap.cli.commands.local.accounts:reset_password")
user.command("exactdocs.bootstrap.cli.commands.local.accounts:user_create", name="create")
user.command("exactdocs.bootstrap.cli.commands.local.accounts:user_disable", name="disable")
user.command("exactdocs.bootstrap.cli.commands.local.accounts:user_enable", name="enable")
user.command(
    "exactdocs.bootstrap.cli.commands.local.accounts:user_reset_password", name="reset-password"
)
app.command("exactdocs.bootstrap.cli.commands.local.indexes:reindex")

index = App(
    name="index",
    help="External search and vector indexes (local: reads this server's settings and database).",
)

app.command(index)
index.command("exactdocs.bootstrap.cli.commands.local.indexes:index_check", name="check")
index.command("exactdocs.bootstrap.cli.commands.local.indexes:index_rebuild", name="rebuild")

ai = App(name="ai", help="AI providers and model roles (local: reads this server's settings).")

app.command(ai)
ai.command("exactdocs.bootstrap.cli.commands.local.ai:ai_check", name="check")
ai.command("exactdocs.bootstrap.cli.commands.local.ai:ai_estimate", name="estimate")

ai_modes = App(
    name="modes",
    help="Which retrieval modes each account role and group may use (local: opens the database).",
)

ai.command(ai_modes)
ai_modes.command("exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_list", name="list")
ai_modes.command(
    "exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_allow",
    name="allow",
    usage="Usage: exactdocs ai modes allow [OPTIONS] MODE...",
)
ai_modes.command("exactdocs.bootstrap.cli.commands.local.ai_modes:ai_modes_reset", name="reset")

models = App(
    name="models",
    help="Local models (exactdocs[local]): fetched once by `pull`, never at run time.",
)

app.command(models)
models.command(
    "exactdocs.bootstrap.cli.commands.local.models:models_pull",
    name="pull",
    usage="Usage: exactdocs models pull [MODEL...]",
)
app.command("exactdocs.bootstrap.cli.commands.local.storage:backup")
app.command("exactdocs.bootstrap.cli.commands.local.storage:restore")
app.command("exactdocs.bootstrap.cli.commands.local.storage:move_to_postgresql")
