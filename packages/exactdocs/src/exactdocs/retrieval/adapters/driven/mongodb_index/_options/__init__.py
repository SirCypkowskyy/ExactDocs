"""The options: read one by one, and held together once checked."""

from exactdocs.retrieval.adapters.driven.mongodb_index._options._readers import (
    read_name,
    read_password,
    read_seconds,
    read_switch,
    read_url,
)
from exactdocs.retrieval.adapters.driven.mongodb_index._options._settings import MongoSettings

__all__ = ["MongoSettings", "read_name", "read_password", "read_seconds", "read_switch", "read_url"]
