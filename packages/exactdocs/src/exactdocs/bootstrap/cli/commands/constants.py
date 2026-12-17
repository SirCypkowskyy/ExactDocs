"""Extended command descriptions for Cyclopts before it imports the handlers.

Cyclopts uses the first paragraph in listings and the entire description on the command.
The registration tests compare these strings with the handler docstrings.
"""

from typing import Final

LOGIN_HELP: Final[str] = """\
Sign in to an instance and store the server URL and an API token for the other commands.

With a token (--token, --token-stdin or EXACTDOCS_TOKEN) no new token is created and the
expiry options do not apply. Otherwise the new token expires after 90 days unless told not to."""
"""Help for login."""

ADD_HELP: Final[str] = """\
Add a library from a git repository and queue its import.

A private repository's credential is accepted from a signed-in session only, never from an
API token: with --git-token-file or --ssh-key you are asked for your password."""
"""Help for add."""

JOBS_CANCEL_HELP: Final[str] = """\
Cancel a queued or running job (needs the contributor role on its library).

A queued job never starts; a running one stops after the step it is running (an embedding
after the batch in flight), keeping what it finished."""
"""Help for jobs cancel."""

SOURCES_EXPORT_HELP: Final[str] = """\
Write the instance's libraries as a sources file that plans no change against it.

Every library you can see, by ID, with every setting a sources file manages and its manual
versions as refs. It holds no credential: a private library gets a comment instead."""
"""Help for sources export."""

REINDEX_HELP: Final[str] = """\
Rebuild the search index from the stored chunks; a running server keeps answering.

Local: opens the database in the data directory (EXACTDOCS_DATA_DIR), so run it where the
server runs (in Docker: `docker exec <container> exactdocs reindex`). Nothing is imported
again. Needed after a release whose notes say "requires reindex"; harmless otherwise. Run one
at a time: a second run started meanwhile drops the first one's new table, which then fails
(the index that answers is not affected)."""
"""Help for reindex."""

INDEX_CHECK_HELP: Final[str] = """\
Compare the external search and vector backends with the stored chunks; list the drift.

Local: reads this server's settings (EXACTDOCS_SEARCH_BACKEND, EXACTDOCS_VECTOR_BACKEND,
[index_backends.<name>]) and database, so run it where the server runs (in Docker:
`docker exec <container> exactdocs index check`). Names every version a backend lost
(missing), holds in part (incomplete) or still holds after it was removed (orphaned). Exits 1
when anything drifted: `exactdocs index rebuild` writes it again."""
"""Help for index check."""

INDEX_REBUILD_HELP: Final[str] = """\
Write the stored chunks and vectors to the external backends again; a server keeps serving.

Local: reads this server's settings and database, so run it where the server runs (in
Docker: `docker exec <container> exactdocs index rebuild`). Nothing is imported or embedded
again: every entry comes from the database. Without --library and --version, versions the
database no longer has are deleted from the backends too. Safe to repeat."""
"""Help for index rebuild."""

AI_CHECK_HELP: Final[str] = """\
Make one minimal call per configured model role and report latency, model and dimensions.

Local: reads this server's settings (EXACTDOCS_AI__..., EXACTDOCS_CONFIG_FILE) and the profiles
stored in its database, so run it where the server runs (in Docker: `docker exec <container>
exactdocs ai check`). Keys are never printed. Exits 1 when a role fails, 2 when none is set."""
"""Help for ai check."""

AI_ESTIMATE_HELP: Final[str] = """\
Print what embedding every version not embedded yet would send and cost, before it starts.

Local: reads this server's settings and database, so run it where the server runs (in
Docker: `docker exec <container> exactdocs ai estimate`). Counts the distinct chunks of every
active version (libraries with AI on) without a vector from the configured embedding model,
at 4 characters per token, priced with the bundled price list: an estimate. It calls no model
and no tokenizer. Exits 2 when no embedding model is configured."""
"""Help for ai estimate."""

AI_MODES_LIST_HELP: Final[str] = """\
Print each mode's state on this instance and the mode rules in force.

Local: reads this server's settings and database, so run it where the server runs. An
account that no rule matches may use every mode; one that rules match may use what its
role's and its groups' rules list, together, and always bm25."""
"""Help for ai modes list."""

AI_MODES_ALLOW_HELP: Final[str] = """\
Set the modes the accounts of a role, or the members of a group, may use.

Replaces the role's or the group's rule and applies from the next search: a call that names
another mode is refused, and a default the account may not use falls back. bm25 is always
allowed. Local: opens the database in the data directory, so run it where the server runs."""
"""Help for ai modes allow."""

AI_MODES_RESET_HELP: Final[str] = """\
Remove the mode rule of a role or a group, so it no longer limits anyone.

Local: opens the database in the data directory, so run it where the server runs."""
"""Help for ai modes reset."""

MODELS_PULL_HELP: Final[str] = """\
Download local models from the Hugging Face Hub into EXACTDOCS_MODELS_DIR.

The only command that contacts the Hub: the server loads `local` profiles' models from that
directory (default: `models` in the data directory) and never downloads one. Run it where
the server runs, then set a profile of kind `local` and a role on it:
`EXACTDOCS_AI__PROVIDERS__LOCAL__KIND=local`,
`EXACTDOCS_AI__EMBEDDING__MODEL=local:BAAI/bge-small-en-v1.5`. A model already there is
skipped without contacting the Hub. Needs the [local] extra. Exits 1 when a model could not
be pulled."""
"""Help for models pull."""

BACKUP_HELP: Final[str] = """\
Write a consistent backup of the instance while the server keeps serving.

Local: reads the data directory (EXACTDOCS_DATA_DIR), so run it where the server runs (in
Docker: `docker exec <container> exactdocs backup - > exactdocs.tar.gz`). The archive holds
the database (libraries, versions, settings, accounts, tokens), the durable job steps and
known_hosts; secret.key only with --include-secret-key."""
"""Help for backup."""

RESTORE_HELP: Final[str] = """\
Restore a backup into an empty data directory, migrating it to this version.

Local: writes to the data directory (EXACTDOCS_DATA_DIR), which must hold no instance yet;
stop the server first. A backup from a newer release is refused. Start `exactdocs serve`
afterwards."""
"""Help for restore."""

MOVE_TO_POSTGRESQL_HELP: Final[str] = """\
Copy this SQLite instance into an empty PostgreSQL database; nothing is imported again.

Local: reads the SQLite instance's data directory (EXACTDOCS_DATA_DIR), so run it where the
instance runs, with every ExactDocs process stopped. Libraries, versions, chunks, vectors (when
the database has pgvector), settings, accounts, API tokens, repository credentials, job
history, usage and AI spend come along. Refused: an instance any ExactDocs process still uses,
a database that is not empty, an unfinished job, rows whose parent is missing, and a secret
key that does not open the stored credentials; a failed move leaves the database empty. The
SQLite instance is left as it was. Then start every process with EXACTDOCS_DATABASE_URL set to
the database and EXACTDOCS_SECRET_KEY set to this instance's key."""
"""Help for move to postgresql."""
