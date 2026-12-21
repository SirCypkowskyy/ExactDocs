"""A model's folder in the models directory, and the marker a complete pull leaves there."""

import json
from pathlib import Path

from exactdocs.bootstrap.ai.constants import MODEL_MARKER, MODEL_NAME
from exactdocs.bootstrap.ai.local._pulled_model import PulledModel
from exactdocs.retrieval.models import ModelRole


def model_folder(models_dir: Path, model: str) -> Path:
    """Name a model's folder in the models directory.

    Args:
        models_dir: ``EXACTDOCS_MODELS_DIR``.
        model: The model's name (``<org>/<name>``).

    Returns:
        ``<models dir>/<org>/<name>``.

    Raises:
        ValueError: The name could leave the directory (``..``, an absolute path).
    """
    if not MODEL_NAME.fullmatch(model) or ".." in model:
        message = f"{model!r} is not a model name (<org>/<name>)"
        raise ValueError(message)
    return models_dir / model


def read_marker(folder: Path) -> PulledModel | None:
    """Read the marker a complete pull leaves in a model's folder.

    Args:
        folder: The model's folder.

    Returns:
        What it records, or ``None`` when the folder has no readable marker.
    """
    try:
        data = json.loads((folder / MODEL_MARKER).read_text(encoding="utf-8"))
        dimensions, revision = data.get("dimensions"), data.get("revision")
        return PulledModel(
            model=str(data["model"]),
            role=ModelRole(data["role"]),
            dimensions=int(dimensions) if dimensions is not None else None,
            revision=str(revision) if revision is not None else None,
        )
    except OSError, ValueError, KeyError, TypeError, AttributeError:
        return None
