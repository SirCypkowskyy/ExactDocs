"""The documented-enum rule: how a list of values reads, and the reviewed exceptions."""

import re
from typing import Final

_NOTED: Final[str] = r"``?([^`\s]+)``?(?:\s*\((?:[^()]|\([^()]*\))*\))?"
"""One code-quoted value without spaces (group 1) and its note, which may hold parentheses."""
QUOTED_VALUE: Final[re.Pattern[str]] = re.compile(_NOTED)
"""Finds each value of a list."""
VALUE_LIST: Final[re.Pattern[str]] = re.compile(
    rf"{_NOTED}(?:(?:\s*,\s*or\s+|\s*,\s*|\s+or\s+|\s*[/|]\s*){_NOTED})+", re.IGNORECASE
)
"""Two or more quoted values joined by commas, slashes, bars or "or"."""
ALTERNATIVE: Final[re.Pattern[str]] = re.compile(r"\bor\b|[/|]", re.IGNORECASE)
"""A joiner that makes the values alternatives; commas alone do not."""
CLOSED_LEAD: Final[re.Pattern[str]] = re.compile(
    r"\b(?:one of(?: the following| these \w+)?|either|allowed values)\W*$", re.IGNORECASE
)
"""Words before a comma list that make it a closed set."""
EXAMPLE_LEAD: Final[re.Pattern[str]] = re.compile(
    r"(?:\be\.g\.|\bfor example|\bsuch as)\s*:?\s*$", re.IGNORECASE
)
"""Words before a list that make its values examples."""
OPEN_TAIL: Final[re.Pattern[str]] = re.compile(
    r"\s*,?\s*or\s+(?!``?[^`\s]+``?|(?:none|null|nothing|empty|unset|absent|the default)\b)",
    re.IGNORECASE,
)
"""A list that goes on with an unquoted alternative is an open set, unless that is "None",
"unset", "absent" or "the default"."""
FORMAT_VALUE: Final[re.Pattern[str]] = re.compile(r"[<{=#@?]|://|./$")
"""A value that is a format, a placeholder or a prefix, not a literal."""
TEXT_COLLECTIONS: Final[frozenset[str]] = frozenset(
    {
        "list",
        "tuple",
        "set",
        "frozenset",
        "Sequence",
        "Collection",
        "Iterable",
        "Iterator",
        "Generator",
        "Union",
    }
)
"""Collections and unions with a ``str`` among their items. A ``dict`` is not read."""
TEXT_WRAPPERS: Final[frozenset[str]] = frozenset(
    {"Annotated", "Final", "Optional", "ClassVar", "Required", "NotRequired", "ReadOnly", "Mapped"}
)
"""Annotations whose first argument is the type."""
DESCRIPTION_KEYWORDS: Final[frozenset[str]] = frozenset({"description", "help"})
"""Keywords of ``Field``, ``Query``, ``Path``, ``Header``, ``Body`` and ``Parameter`` calls."""
DOCUMENTED_ENUM_EXCEPTIONS: Final[dict[str, str]] = {
    "exactdocs_kernel/listing:Sort.spec": (
        "`field` and `-field` are the two spellings of any column"
    ),
    "exactdocs_kernel/listing:parse_sort.raw": (
        "`field` and `-field` are the two spellings of any column"
    ),
    "exactdocs_kernel/network/_proxies:proxy_failure.target": (
        "`host` and `host:port` are forms of any host"
    ),
    "exactdocs_kernel/network/_outbound:OutboundNetwork.proxy_for.return": (
        "a proxy URL; the quoted pairs are the schemes that use one"
    ),
    "exactdocs_kernel/network/_no_proxy:published_entry.return": (
        "any domain; the quoted values are the prefixes it loses"
    ),
    "bootstrap/cli/library/_catalog:removal_prompt.target": (
        "`/owner/repo` and `/owner/repo/ref` are forms of an ID"
    ),
    "bootstrap/cli/library/_catalog:remove.target": (
        "`/owner/repo` and `/owner/repo/ref` are forms of an ID"
    ),
    "bootstrap/storage/database/_location:shown_url.return": (
        "any URL; the quoted values are the keys it drops"
    ),
    "bootstrap/indexes/kinds:IndexBackendKind.name": (
        "any backend name; the quoted values are the settings that take it"
    ),
    "bootstrap/storage/libsql/_cursor:Cursor.executemany.sql": (
        "any SQL text; the docstring names the statement kinds"
    ),
    "bootstrap/serving/field_error:FieldError.loc": (
        "a path into the request; only its first item is a location"
    ),
    "bootstrap/settings/_auth/_sign_in_fields:SignInProviderFields.username_claim": (
        "any claim name; the two from ADFS are examples"
    ),
    "bootstrap/settings/_presets:_microsoft_issuer.tenant": (
        "a directory ID or one of three names: an open set"
    ),
    "identity/adapters/driven/_svg:_pixels.value": (
        "any attribute text; `width` and `height` name the attributes"
    ),
    "identity/adapters/driven/oidc/_provider:OidcClaimNames.username": (
        "any claim name; the two from ADFS are examples"
    ),
    "identity/use_cases/_libraries/_sharing:Sharing.log_page.sort": (
        "`field` and `-field` are the two spellings of any column"
    ),
    "ingestion/adapters/driven/git_cli/_folder/_sparse:_anchored.return": (
        "sparse-checkout lines; `None` and `[]` are not text values"
    ),
    "ingestion/adapters/driving/mcp/_spelling:repository_key.return": (
        "any host and path; the quoted values are the suffixes it loses"
    ),
    "ingestion/dtos/_sources/_file:SourceLibrary.include_paths": (
        "any folder, file or glob; the quoted values are the default extensions"
    ),
    "ingestion/models/_libraries/_sources_plan:_repository_key.return": (
        "any URL; the quoted values are the suffixes it loses"
    ),
    "retrieval/adapters/driven/ai_answerer_sdk/_agent:article_outline.path": (
        "an article path; the quoted names are the tools that give it"
    ),
    "retrieval/adapters/driving/mcp/_reading:register_reading_tools.read_chunk_tool.chunk_id": (
        "any chunk ID; the quoted names are the fields that carry one"
    ),
    "retrieval/dtos/_reads:ReadChunkQuery.chunk_id": (
        "any chunk ID; the quoted names are the fields that carry one"
    ),
    "retrieval/models/_search/_agent/_guidance:_guidance_text.return": (
        "any text; the quoted values are the characters it escapes"
    ),
}
"""Reviewed false positives, as ``domain/module:Owner.field``, each with the reason.

Only prose that mentions values without limiting the field to them belongs here. A test fails
when an entry no longer matches a finding in the source."""
