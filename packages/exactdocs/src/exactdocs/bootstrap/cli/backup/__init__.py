"""``exactdocs backup`` and ``exactdocs restore``: one archive holds a whole instance.

A backup is a gzipped tar of consistent SQLite snapshots, taken with SQLite's online backup API
while the server keeps serving, plus the small files of the data directory that matter:

- ``exactdocs.db``: everything ExactDocs stores (libraries, versions, articles, chunks, images,
  settings, accounts, sessions, token hashes, encrypted repository credentials);
- ``jobs.sqlite``: DBOS's durable steps, so an import that was running resumes after a restore;
- ``known_hosts``: the SSH host keys trusted so far;
- ``secret.key``: only on request, because next to the encrypted credentials it decrypts them;
- ``manifest.json``: the archive format, the ExactDocs version and schema revision, and a
  SHA-256 of every other member.

``jobs.sqlite`` is copied before the database: a resumed import may then redo a step the database
already recorded (steps are idempotent), but never skip one it lacks.

A restore writes into a data directory that holds no instance yet, refuses a schema newer than
this build knows, and migrates an older one, as ``serve`` would.
"""

from exactdocs.bootstrap.cli.backup._create import create_backup, sweep_stale_staging
from exactdocs.bootstrap.cli.backup._created import BackupSummary
from exactdocs.bootstrap.cli.backup._database import database_path
from exactdocs.bootstrap.cli.backup._error import BackupError
from exactdocs.bootstrap.cli.backup._restore import restore_backup
from exactdocs.bootstrap.cli.backup._restore_summary import RestoreSummary

__all__ = [
    "BackupError",
    "BackupSummary",
    "RestoreSummary",
    "create_backup",
    "database_path",
    "restore_backup",
    "sweep_stale_staging",
]
