"""The root app and its local account groups."""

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
