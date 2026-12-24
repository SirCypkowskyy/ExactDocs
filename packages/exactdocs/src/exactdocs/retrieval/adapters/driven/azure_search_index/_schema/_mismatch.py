"""How an existing index differs from ExactDocs' definition, and what can be added to it."""

from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document
from exactdocs.retrieval.adapters.driven.azure_search_index._schema._definition import (
    semantic_configuration,
    semantic_fields,
)
from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_BM25,
    AZURE_SEARCH_FIELD_ATTRIBUTES,
    AZURE_SEARCH_SCORING_PROFILE,
    AZURE_SEARCH_SEMANTIC_FIELDS,
    AZURE_SEARCH_VECTOR_PROFILE,
)


def _field_mismatch(wanted: Document, found: Document | None) -> str | None:
    """Say how an existing field differs from what ExactDocs needs.

    Args:
        wanted: The field ExactDocs defines.
        found: The index's field of that name, if any.

    Returns:
        What differs, or ``None`` when the field serves.
    """
    name = wanted["name"]
    if found is None:
        return f"it has no field {name!r}"
    if found.get("type") != wanted["type"]:
        return f"the field {name!r} is {found.get('type')}, not {wanted['type']}"
    missing = [a for a in AZURE_SEARCH_FIELD_ATTRIBUTES if wanted.get(a) and not found.get(a)]
    if missing:
        return f"the field {name!r} is not {' or '.join(missing)}"
    if wanted.get("analyzer") and found.get("analyzer") != wanted["analyzer"]:
        analyzer = found.get("analyzer")
        return f"the field {name!r} is analysed by {analyzer!r}, not {wanted['analyzer']!r}"
    if wanted.get("dimensions") and found.get("dimensions") != wanted["dimensions"]:
        return (
            f"the field {name!r} holds vectors of {found.get('dimensions')} dimensions, not "
            f"{wanted['dimensions']} (the embedding model's)"
        )
    return None


def index_mismatch(wanted: Document, found: Document) -> str | None:
    """Say how an existing index differs from what ExactDocs needs (``None``: it serves).

    Extra fields are fine; a missing or different one, another similarity, a missing scoring
    profile or a vector profile that does not compare by cosine are not.

    Args:
        wanted: ExactDocs' definition.
        found: The index's definition.

    Returns:
        The first difference, or ``None``.
    """
    fields = {f.get("name"): f for f in found.get("fields") or []}
    for spec in wanted["fields"]:
        problem = _field_mismatch(spec, fields.get(spec["name"]))
        if problem:
            return problem
    similarity = (found.get("similarity") or {}).get("@odata.type", AZURE_SEARCH_BM25)
    if similarity != AZURE_SEARCH_BM25:
        return f"it ranks with {similarity}, not BM25"
    profiles = {p.get("name"): p for p in found.get("scoringProfiles") or []}
    weights = ((profiles.get(AZURE_SEARCH_SCORING_PROFILE) or {}).get("text") or {}).get("weights")
    wanted_weights = wanted["scoringProfiles"][0]["text"]["weights"]
    if not weights or {k: float(v) for k, v in weights.items()} != wanted_weights:
        return (
            f"its scoring profile {AZURE_SEARCH_SCORING_PROFILE!r} is missing or weighs otherwise"
        )
    if "vectorSearch" not in wanted:
        return None
    search = found.get("vectorSearch") or {}
    profile = next(
        (p for p in search.get("profiles") or [] if p.get("name") == AZURE_SEARCH_VECTOR_PROFILE),
        {},
    )
    algorithm = next(
        (a for a in search.get("algorithms") or [] if a.get("name") == profile.get("algorithm")),
        {},
    )
    parameters = algorithm.get("hnswParameters") or algorithm.get("exhaustiveKnnParameters") or {}
    if parameters.get("metric", "cosine") != "cosine" or not algorithm:
        return f"its vector profile {AZURE_SEARCH_VECTOR_PROFILE!r} is missing or not cosine"
    return None


def _prioritized(configuration: Document) -> tuple[str | None, tuple[str, ...], tuple[str, ...]]:
    """Return the fields a semantic configuration ranks by.

    Args:
        configuration: The configuration (REST shape).

    Returns:
        Its title field, its content fields and its keyword fields, in their order.
    """
    fields = configuration.get("prioritizedFields") or {}
    title = (fields.get("titleField") or {}).get("fieldName")
    content = tuple(f.get("fieldName") for f in fields.get("prioritizedContentFields") or [])
    keywords = tuple(f.get("fieldName") for f in fields.get("prioritizedKeywordsFields") or [])
    return title, content, keywords


def semantic_mismatch(name: str, found: Document) -> str | None:
    """Say how an index's semantic parts differ from ExactDocs' (``None``: they serve, or are none).

    Missing parts (the plain-text fields, the configuration) can be added to the index; a field
    of that name of another kind, or a configuration of that name over other fields, cannot.

    Args:
        name: The ``semantic_configuration`` option.
        found: The index's definition.

    Returns:
        The first difference, or ``None``.
    """
    fields = {f.get("name"): f for f in found.get("fields") or []}
    for spec in semantic_fields():
        existing = fields.get(spec["name"])
        problem = None if existing is None else _field_mismatch(spec, existing)
        if problem:
            return problem
    configurations = (found.get("semantic") or {}).get("configurations") or []
    existing = next((c for c in configurations if c.get("name") == name), None)
    if existing is not None and _prioritized(existing) != _prioritized(
        semantic_configuration(name)
    ):
        title, content = AZURE_SEARCH_SEMANTIC_FIELDS
        return (
            f"its semantic configuration {name!r} ranks other fields than {title!r} (title) and "
            f"{content!r} (content)"
        )
    return None


def with_semantic(name: str, found: Document) -> Document | None:
    """Return the index's definition with the missing semantic parts added.

    Args:
        name: The ``semantic_configuration`` option.
        found: The index's definition, which ``semantic_mismatch`` accepted.

    Returns:
        The definition to update the index with (its etag kept, so a concurrent change is not
        overwritten), or ``None`` when nothing is missing.
    """
    names = {f.get("name") for f in found.get("fields") or []}
    missing = [spec for spec in semantic_fields() if spec["name"] not in names]
    semantic = dict(found.get("semantic") or {})
    configurations = list(semantic.get("configurations") or [])
    has_configuration = any(c.get("name") == name for c in configurations)
    if not missing and has_configuration:
        return None
    if not has_configuration:
        configurations.append(semantic_configuration(name))
    semantic["configurations"] = configurations
    kept = {k: v for k, v in found.items() if not k.startswith("@odata.") or k == "@odata.etag"}
    return kept | {"fields": [*(found.get("fields") or []), *missing], "semantic": semantic}
