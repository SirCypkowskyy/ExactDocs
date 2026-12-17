"""What the library, docs and token commands do through ``ApiClient``, and how they print it.

Kept apart from the ``commands`` package so the work can be tested against an in-process server. Everything a
server (or a repository) sends is untrusted: human output goes through ``printable``, and JSON
output is ``json.dumps`` with its default ASCII escaping, so no control character reaches a
terminal either way.

Exit codes (``exit_code``): 0 done, 1 other failure, 2 usage or a rejected input, 3 not found,
4 conflict (an import is running, the library exists), 5 not signed in or refused, 6 an import
or a sync failed.
"""

from exactdocs.bootstrap.cli.library._catalog import (
    find_library,
    list_libraries,
    query_docs,
    removal_prompt,
    remove,
    split_target,
)
from exactdocs.bootstrap.cli.library._errors.import_failed import ImportFailedError
from exactdocs.bootstrap.cli.library._errors.sources_failed import SourcesFailedError
from exactdocs.bootstrap.cli.library._errors.status import exit_code
from exactdocs.bootstrap.cli.library._errors.usage import UsageError
from exactdocs.bootstrap.cli.library._files import read_secret
from exactdocs.bootstrap.cli.library._imports import (
    add_library,
    add_version,
    parse_tag_rules,
    preview_import,
)
from exactdocs.bootstrap.cli.library._jobs import cancel_job, wait_for_job
from exactdocs.bootstrap.cli.library._output import dump, say, say_table, table, to_stderr
from exactdocs.bootstrap.cli.library._sources.apply import apply_sources, plan_sources
from exactdocs.bootstrap.cli.library._sources.document import sources_document
from exactdocs.bootstrap.cli.library._sources.entry import source_entry
from exactdocs.bootstrap.cli.library._sources.export import export_sources, unfinished_note
from exactdocs.bootstrap.cli.library._sources.exported import ExportedLibrary
from exactdocs.bootstrap.cli.library._sources.read import read_sources
from exactdocs.bootstrap.cli.library._sync import sync_library
from exactdocs.bootstrap.cli.library._tokens import (
    create_token,
    token_create,
    token_list,
    token_revoke,
)

__all__ = [
    "ExportedLibrary",
    "ImportFailedError",
    "SourcesFailedError",
    "UsageError",
    "add_library",
    "add_version",
    "apply_sources",
    "cancel_job",
    "create_token",
    "dump",
    "exit_code",
    "export_sources",
    "find_library",
    "list_libraries",
    "parse_tag_rules",
    "plan_sources",
    "preview_import",
    "query_docs",
    "read_secret",
    "read_sources",
    "removal_prompt",
    "remove",
    "say",
    "say_table",
    "source_entry",
    "sources_document",
    "split_target",
    "sync_library",
    "table",
    "to_stderr",
    "token_create",
    "token_list",
    "token_revoke",
    "unfinished_note",
    "wait_for_job",
]
