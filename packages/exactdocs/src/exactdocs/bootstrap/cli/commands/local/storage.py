"""Storage commands."""

import asyncio
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Annotated

from cyclopts import Parameter

from exactdocs.bootstrap.cli.backup import (
    BackupError,
    BackupSummary,
    create_backup,
    restore_backup,
    sweep_stale_staging,
)
from exactdocs.bootstrap.cli.commands.registry import app
from exactdocs.bootstrap.cli.constants import (
    EXIT_FAILED,
    STAGING_PREFIX,
)
from exactdocs.bootstrap.cli.move_to_postgres import MoveError, MoveSummary, move_to_postgres
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings


@app.command
def backup(
    path: Annotated[
        str,
        Parameter(
            help="Archive to write (.tar.gz), which must not exist; `-` for stdout.",
            allow_leading_hyphen=True,
        ),
    ],
    *,
    include_secret_key: Annotated[
        bool,
        Parameter(
            help="Also store secret.key. The archive then opens the stored repository "
            "credentials: keep it as safe as the key."
        ),
    ] = False,
) -> None:
    """Write a consistent backup of the instance while the server keeps serving.

    Local: reads the data directory (EXACTDOCS_DATA_DIR), so run it where the server runs (in
    Docker: `docker exec <container> exactdocs backup - > exactdocs.tar.gz`). The archive holds
    the database (libraries, versions, settings, accounts, tokens), the durable job steps and
    known_hosts; secret.key only with --include-secret-key.

    Args:
        path: Archive to write (.tar.gz), which must not exist; `-` for stdout.
        include_secret_key: Also store secret.key. The archive then opens the stored repository
            credentials: keep it as safe as the key.

    Raises:
        SystemExit: The archive would go to a terminal, or the backup failed.
    """
    settings = Settings()
    to_stdout = path == "-"
    if to_stdout and sys.stdout.isatty():
        message = "exactdocs: the archive is binary; redirect it (`backup - > file.tar.gz`)"
        raise SystemExit(message)
    report = sys.stderr if to_stdout else sys.stdout
    try:
        summary = (
            _backup_to_stdout(settings, include_secret_key=include_secret_key)
            if to_stdout
            else create_backup(settings, Path(path), include_secret_key=include_secret_key)
        )
    except BackupError as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from exc
    where = "stdout" if to_stdout else str(summary.path)
    report.write(
        f"Backed up {', '.join(summary.members)} (schema {summary.schema_revision}, "
        f"{summary.size} bytes) to {where}.\n"
    )
    if not include_secret_key:
        report.write(
            "secret.key is not in it: keep the key (or EXACTDOCS_SECRET_KEY) apart, or stored "
            "repository credentials must be sent again after a restore.\n"
        )


def _backup_to_stdout(settings: Settings, *, include_secret_key: bool) -> BackupSummary:
    """Write the archive to a temporary file, then copy it to stdout.

    Args:
        settings: Where the instance keeps its data.
        include_secret_key: Also store ``secret.key``.

    Returns:
        What was written (its path no longer exists).
    """
    # In the data dir: writable wherever the server runs (a container may have no usable /tmp).
    sweep_stale_staging(settings.data_dir)
    with tempfile.TemporaryDirectory(dir=settings.data_dir, prefix=STAGING_PREFIX) as tmp:
        summary = create_backup(
            settings, Path(tmp) / "backup.tar.gz", include_secret_key=include_secret_key
        )
        with summary.path.open("rb") as archive:
            shutil.copyfileobj(archive, sys.stdout.buffer)
        sys.stdout.buffer.flush()
    return summary


@app.command
def restore(
    path: Annotated[str, Parameter(help="Archive written by `exactdocs backup`.")],
) -> None:
    """Restore a backup into an empty data directory, migrating it to this version.

    Local: writes to the data directory (EXACTDOCS_DATA_DIR), which must hold no instance yet;
    stop the server first. A backup from a newer release is refused. Start `exactdocs serve`
    afterwards.

    Args:
        path: Archive written by `exactdocs backup`.

    Raises:
        SystemExit: The restore failed.
    """
    settings = Settings()
    try:
        summary = asyncio.run(restore_backup(settings, Path(path)))
    except (BackupError, StartupError, OSError) as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from exc
    migrated = (
        f", migrated {summary.schema_from} -> {summary.schema_to}"
        if summary.schema_to != summary.schema_from
        else ""
    )
    sys.stdout.write(
        f"Restored {', '.join(summary.members)} from ExactDocs {summary.version} into "
        f"{settings.data_dir}{migrated}.\n"
    )
    if "secret.key" not in summary.members and not settings.secret_key:
        sys.stdout.write(
            "The backup holds no secret.key: stored repository credentials open only with the "
            f"key they were sealed with. Copy that secret.key into {settings.data_dir} (or set "
            "EXACTDOCS_SECRET_KEY) before `exactdocs serve`; otherwise their libraries keep "
            "serving and ask for the credential again.\n"
        )
    if summary.reindex_required:
        sys.stdout.write("The search index is in an older format: run `exactdocs reindex`.\n")


@app.command
def move_to_postgresql(
    url: Annotated[
        str,
        Parameter(
            help="The empty PostgreSQL database: postgresql://user@host/database (the password "
            "from PGPASSWORD or ~/.pgpass keeps it off the command line)."
        ),
    ],
) -> None:
    """Copy this SQLite instance into an empty PostgreSQL database; nothing is imported again.

    Local: reads the SQLite instance's data directory (EXACTDOCS_DATA_DIR), so run it where the
    instance runs, with every ExactDocs process stopped. Libraries, versions, chunks, vectors (when
    the database has pgvector), settings, accounts, API tokens, repository credentials, job
    history, usage and AI spend come along. Refused: an instance any ExactDocs process still uses,
    a database that is not empty, an unfinished job, rows whose parent is missing, and a secret
    key that does not open the stored credentials; a failed move leaves the database empty. The
    SQLite instance is left as it was. Then start every process with EXACTDOCS_DATABASE_URL set to
    the database and EXACTDOCS_SECRET_KEY set to this instance's key.

    Args:
        url: The empty PostgreSQL database: postgresql://user@host/database (the password
            from PGPASSWORD or ~/.pgpass keeps it off the command line).

    Raises:
        SystemExit: The move was refused or failed; the database holds nothing of it.
    """
    settings = Settings()
    try:
        summary = asyncio.run(move_to_postgres(settings, url))
    except MoveError as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from exc
    _report_move(summary)
    if summary.search_error is not None:
        raise SystemExit(EXIT_FAILED)


def _report_move(summary: MoveSummary) -> None:
    """Say what a move copied, and what the operator does next.

    Args:
        summary: What the move did.
    """
    rows = sum(summary.rows.values())
    sys.stdout.write(
        f"Copied {summary.source} (schema {summary.schema_revision}) into {summary.target}: "
        f"{rows} rows in {len(summary.rows)} tables, every count checked.\n"
    )
    if summary.vectors:
        sys.stdout.write(f"Copied {summary.vectors} vectors into pgvector.\n")
    if summary.vectors_dropped:
        sys.stdout.write(
            f"{summary.vectors_dropped} vectors were not copied: the database has no pgvector "
            "(a superuser runs CREATE EXTENSION vector in it). Their embedding spaces are retired: "
            "once pgvector is there, the configured embedding model embeds every version again.\n"
        )
    if summary.search_error is None:
        sys.stdout.write(f"Search index rebuilt: {summary.search_entries} chunks.\n")
    else:
        sys.stdout.write(
            f"The data is in place, but the search index could not be built "
            f"({summary.search_error}): run `exactdocs reindex` with the PostgreSQL settings "
            "before serving.\n"
        )
    key = (
        "the EXACTDOCS_SECRET_KEY this command ran with"
        if summary.key_source == "EXACTDOCS_SECRET_KEY"
        else f"the key in {summary.key_source} (EXACTDOCS_SECRET_KEY=$(cat {summary.key_source}))"
    )
    sys.stdout.write(
        f"Start every process with EXACTDOCS_DATABASE_URL set to that database and "
        f"EXACTDOCS_SECRET_KEY set to {key}: the stored credentials open only with it. Job step "
        "history (jobs.sqlite) is not carried over. The SQLite instance is unchanged: keep it "
        "until the PostgreSQL one serves.\n"
    )
    if summary.previous_key_needed:
        sys.stdout.write(
            "Some stored credentials open only with EXACTDOCS_SECRET_KEY_PREVIOUS: set it to the "
            "same previous key on every PostgreSQL process too, until they are sent again.\n"
        )
