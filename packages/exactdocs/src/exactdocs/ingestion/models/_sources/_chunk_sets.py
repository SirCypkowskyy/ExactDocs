"""The hash that keys a chunk set: what a library's chunking settings and the code cut with."""

import hashlib
import json

from exactdocs.ingestion.constants import (
    CHUNKER_VERSION,
    DEFAULT_CHUNKER,
    MAX_HEADING_LEVEL,
    MERGED_HEADINGS_VERSION,
    PARSER_VERSION,
)
from exactdocs.ingestion.models._sources._chunking import ChunkingConfig


def chunking_config_hash(config: ChunkingConfig, engine: str = "") -> str:
    """Return the hash that keys chunk sets: the effective config plus both version constants.

    ``engine`` names the library an adapter cuts with and its version, so upgrading it re-chunks.

    A fix to the parser or the chunker changes it, so stored articles are re-chunked instead of
    reusing a chunk set made by older code. The size bounds and the chunker are added only when
    they differ from the defaults, so the chunk sets stored before they existed stay valid.
    A config that can merge headings into a chunk (a split level above h6, or ``min_chars``) also
    names ``MERGED_HEADINGS_VERSION``: its chunks record those headings, and a set cut before
    they did is cut again instead of reused. The others cut at every heading (``max_chars`` only
    cuts whole sections), so their chunk sets already tell every heading and keep their hash.
    ``max_section_chars`` is named whenever it bounds the chunks (#141), so the default config's
    hash changed with it and changes again with ``DEFAULT_MAX_SECTION_CHARS``; a config without
    it cuts as before #141 and keeps the hash it had.

    Args:
        config: The chunking settings.
        engine: The cutting library and its version.

    Returns:
        32 hexadecimal characters.
    """
    fields: list[object] = [PARSER_VERSION, CHUNKER_VERSION, config.split_depth, engine]
    extra = (config.min_chars, config.max_chars, config.chunker)
    if extra != (0, None, DEFAULT_CHUNKER):
        fields.extend(extra)
    if config.split_depth < MAX_HEADING_LEVEL or config.min_chars:  # it can merge headings
        fields.append(f"headings-{MERGED_HEADINGS_VERSION}")
    if config.max_section_chars is not None:
        fields.append(f"sections-{config.max_section_chars}")
    payload = json.dumps(fields, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:32]
