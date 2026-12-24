"""IdentityModule's ports come from the five use-case groups, declared the same way in both."""

import ast
import inspect

from exactdocs.identity.module._ports import IdentityPorts
from exactdocs.identity.use_cases import (
    AccountUseCases,
    ExternalSignInUseCases,
    LibraryUseCases,
    RoleRuleUseCases,
    SignInUseCases,
)

GROUPS = (
    SignInUseCases,
    AccountUseCases,
    ExternalSignInUseCases,
    RoleRuleUseCases,
    LibraryUseCases,
)


def declared(cls: type) -> dict[str, tuple[str, object]]:
    """Each field of a dataclass with its annotation and its docstring, as the source has them."""
    body = ast.parse(inspect.getsource(cls)).body[0]
    assert isinstance(body, ast.ClassDef)
    fields = {}
    for node, after in zip(body.body, [*body.body[1:], None], strict=True):
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            doc = after.value if isinstance(after, ast.Expr) else None
            doc = doc.value if isinstance(doc, ast.Constant) else None
            fields[node.target.id] = (ast.unparse(node.annotation), doc)
    return fields


def test_each_port_comes_from_exactly_one_group_with_the_same_type_and_docstring() -> None:
    module = declared(IdentityPorts)
    groups = [declared(group) for group in GROUPS]

    assert sorted(name for group in groups for name in group) == sorted(module)
    for group in groups:
        for name, field in group.items():
            assert field == module[name], name
