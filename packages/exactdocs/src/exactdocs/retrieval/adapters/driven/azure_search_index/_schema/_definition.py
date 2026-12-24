"""The definition of an ExactDocs index (REST shape)."""

from exactdocs.retrieval.adapters.driven.azure_search_index._rows import Document
from exactdocs.retrieval.constants._indexes import HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT
from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_ANALYZER,
    AZURE_SEARCH_BM25,
    AZURE_SEARCH_FACETED_FIELDS,
    AZURE_SEARCH_FILTER_FIELDS,
    AZURE_SEARCH_HNSW,
    AZURE_SEARCH_KEY_FIELD,
    AZURE_SEARCH_SCORING_PROFILE,
    AZURE_SEARCH_SEMANTIC_FIELDS,
    AZURE_SEARCH_SORTED_FIELDS,
    AZURE_SEARCH_TEXT_FIELDS,
    AZURE_SEARCH_VECTOR_FIELD,
    AZURE_SEARCH_VECTOR_PROFILE,
)


def semantic_configuration(name: str) -> Document:
    """Return ExactDocs' semantic configuration of a space's index (REST shape).

    Args:
        name: The ``semantic_configuration`` option.

    Returns:
        The configuration: the headings as its title field, the text as its content field.
    """
    title, content = AZURE_SEARCH_SEMANTIC_FIELDS
    return {
        "name": name,
        "prioritizedFields": {
            "titleField": {"fieldName": title},
            "prioritizedContentFields": [{"fieldName": content}],
        },
    }


def semantic_fields() -> list[Document]:
    """Return the plain-text fields the semantic ranker reads (REST shape).

    Returns:
        ``title`` and ``content``: searchable and retrievable strings (what a semantic
        configuration's fields must be), with the default analyzer; never filtered on.
    """
    return [
        {
            "name": name,
            "type": "Edm.String",
            "searchable": True,
            "retrievable": True,
            "filterable": False,
            "sortable": False,
            "facetable": False,
        }
        for name in AZURE_SEARCH_SEMANTIC_FIELDS
    ]


def index_definition(name: str, dimensions: int | None, semantic: str | None = None) -> Document:
    """Return the definition of an ExactDocs index (REST shape).

    Args:
        name: The index.
        dimensions: A space's dimensions; ``None`` for the search index (no vector field).
        semantic: A space's semantic configuration (``semantic_configuration``), if any.

    Returns:
        The definition: the key, the filter fields, the words (whitespace analyzer, BM25, the
        scoring profile) and, for a space, the vector field and its HNSW profile (cosine); with
        ``semantic``, the plain-text fields and the semantic configuration over them.
    """
    plain = {"searchable": False, "filterable": False, "sortable": False, "facetable": False}
    fields: list[Document] = [
        {"name": AZURE_SEARCH_KEY_FIELD, "type": "Edm.String", "key": True}
        | plain
        | {"filterable": True},
        *(
            {"name": name, "type": "Edm.String"}
            | plain
            | {
                "filterable": True,
                "sortable": name in AZURE_SEARCH_SORTED_FIELDS,
                "facetable": name in AZURE_SEARCH_FACETED_FIELDS,
            }
            for name in AZURE_SEARCH_FILTER_FIELDS
        ),
        {"name": "article_path", "type": "Edm.String"} | plain,
        {"name": "tags", "type": "Collection(Edm.String)"} | plain | {"filterable": True},
        *(
            {"name": name, "type": "Edm.String"}
            | plain
            | {"searchable": True, "retrievable": False, "analyzer": AZURE_SEARCH_ANALYZER}
            for name in AZURE_SEARCH_TEXT_FIELDS
        ),
    ]
    weights = (HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT)
    definition: Document = {
        "name": name,
        "fields": fields,
        "similarity": {"@odata.type": AZURE_SEARCH_BM25},
        "scoringProfiles": [
            {
                "name": AZURE_SEARCH_SCORING_PROFILE,
                "text": {"weights": dict(zip(AZURE_SEARCH_TEXT_FIELDS, weights, strict=True))},
            }
        ],
        "defaultScoringProfile": AZURE_SEARCH_SCORING_PROFILE,
    }
    if dimensions is None:
        return definition
    if semantic is not None:
        fields.extend(semantic_fields())
        definition["semantic"] = {"configurations": [semantic_configuration(semantic)]}
    fields.append(
        {
            "name": AZURE_SEARCH_VECTOR_FIELD,
            "type": "Collection(Edm.Single)",
            "searchable": True,
            "retrievable": False,
            "stored": False,
            "dimensions": dimensions,
            "vectorSearchProfile": AZURE_SEARCH_VECTOR_PROFILE,
        }
    )
    return definition | {
        "vectorSearch": {
            "algorithms": [
                {"name": AZURE_SEARCH_HNSW, "kind": "hnsw", "hnswParameters": {"metric": "cosine"}}
            ],
            "profiles": [{"name": AZURE_SEARCH_VECTOR_PROFILE, "algorithm": AZURE_SEARCH_HNSW}],
        }
    }
