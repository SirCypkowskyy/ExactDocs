"""``Settings`` keeps its fields, their order and their schema when its modules move (#1035).

The snapshot is the schema the settings had in ``bootstrap/settings/_unsplit.py``, before they were
cut into topic modules; run with ``UPDATE_SNAPSHOTS=1`` after a deliberate settings change.
"""

import json
import os
from pathlib import Path

from exactdocs.bootstrap.settings import Settings

SNAPSHOT = Path(__file__).parent / "snapshots" / "settings_schema.json"


def test_settings_schema_matches_the_snapshot_in_field_order() -> None:
    actual = json.dumps(Settings.model_json_schema(), indent=2) + "\n"
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        SNAPSHOT.write_text(actual)
    assert actual == SNAPSHOT.read_text(), "run with UPDATE_SNAPSHOTS=1 to update"
