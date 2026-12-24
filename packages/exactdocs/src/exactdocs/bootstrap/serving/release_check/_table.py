"""The table that keeps the switch and the last answer."""

from sqlalchemy import Boolean, Column, Integer, MetaData, Table, Text

release_check_table = Table(
    "bootstrap_release_check",
    MetaData(),
    Column("id", Integer, primary_key=True),  # always 1: one row for the instance
    Column("enabled", Boolean),  # the web UI's switch; NULL: never switched
    Column("latest", Text),  # the latest stable release PyPI named
    Column("checked_at", Text),  # ISO 8601 with offset: the last request, answered or not
)
