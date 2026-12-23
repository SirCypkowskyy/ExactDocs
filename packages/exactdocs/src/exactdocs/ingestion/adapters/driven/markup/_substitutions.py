"""Limit what reStructuredText substitutions add to an article."""

from docutils import nodes
from docutils.transforms import Transform
from docutils.transforms.references import Substitutions

from exactdocs.ingestion.adapters.driven.markup._repeats import Repeats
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
        key = self._key(name)
        if key is None:
            return 0
        pending = [] if key in lengths else [key]
        while pending:  # no recursion: a chain of definitions may be longer than the call stack
            current = pending[-1]
            if lengths.get(current):  # counted since another definition queued it too
                pending.pop()
                continue
            definition = self.document.substitution_defs[current]
            inner = [
                found
                for node in definition.findall(nodes.substitution_reference)
                if (found := self._key(node["refname"])) is not None
            ]
            if current not in lengths:
                lengths[current] = 0  # a circle ends here
                pending += [found for found in dict.fromkeys(inner) if found not in lengths]
                continue
            pending.pop()
            lengths[current] = (
                _SUBSTITUTION_COST
                + len(definition.rawsource)
                + sum(lengths[found] for found in inner)
            )
        return lengths[key]

    def _key(self, name: str) -> str | None:
        """Find the definition a reference names, as docutils does.

        Args:
            name: The substitution's name, as referenced.

        Returns:
            The definition's name, or None when there is none.
        """
        if name in self.document.substitution_defs:
            return name
        return self.document.substitution_names.get(name.lower())
