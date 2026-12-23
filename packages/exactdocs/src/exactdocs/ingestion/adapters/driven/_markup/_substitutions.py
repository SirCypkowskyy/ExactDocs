"""Limit what reStructuredText substitutions add to an article."""

from docutils import nodes
from docutils.transforms import Transform
from docutils.transforms.references import Substitutions

from exactdocs.ingestion.adapters.driven._markup._repeats import Repeats
from exactdocs.ingestion.constants._restructuredtext import _CONTEXT_SETTING, _SUBSTITUTION_COST


class LimitSubstitutions(Transform):
    """Leave ``|name|`` as written once the article's substitutions pass the budget.

    docutils copies a definition at every use and has no limit of its own.
    """

    default_priority = Substitutions.default_priority - 1

    def apply(self, **kwargs: object) -> None:
        """Take each use's full text off the budget, before docutils copies any.

        Args:
            **kwargs: Unused; docutils' signature.
        """
        del kwargs
        context: Repeats = getattr(self.document.settings, _CONTEXT_SETTING)
        lengths: dict[str, int] = {}
        for node in list(self.document.findall(nodes.substitution_reference)):
            length = self._length(node["refname"], lengths)
            if not context.spend(length, "substitutions"):
                node.replace_self(nodes.Text(node.rawsource))

    def _length(self, name: str, lengths: dict[str, int]) -> int:
        """How much one use of a substitution writes, the ones inside it included.

        Args:
            name: The substitution's name, as referenced.
            lengths: The lengths known so far, by name.

        Returns:
            The length in characters (docutils itself refuses a definition that names itself).
        """
        definitions = self.document.substitution_defs
        key = name if name in definitions else self.document.substitution_names.get(name.lower())
        if key is None:
            return 0
        if key not in lengths:
            lengths[key] = 0  # a circle ends here
            definition = definitions[key]
            lengths[key] = (
                _SUBSTITUTION_COST
                + len(definition.rawsource)
                + sum(
                    self._length(inner["refname"], lengths)
                    for inner in definition.findall(nodes.substitution_reference)
                )
            )
        return lengths[key]
