"""The model that ran one step of a search."""

from exactdocs.retrieval.models import ModeChoice, RetrievalStep


def model_of(choice: ModeChoice, step: RetrievalStep) -> str | None:
    """Name the model that runs a step under a choice.

    Args:
        choice: The choice, with the models of the library's roles.
        step: The step.

    Returns:
        The model, or ``None`` when no model runs the step or its name is not known.
    """
    return None if step.role is None else choice.models.get(step.role)
