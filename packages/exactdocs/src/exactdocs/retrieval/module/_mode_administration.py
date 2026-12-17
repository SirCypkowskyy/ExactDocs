"""The use cases that read and change which retrieval mode a library, an account or a role uses."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._inputs import CatalogReads, SearchPolicy
from exactdocs.retrieval.module._shared import Foundation
from exactdocs.retrieval.ports.driving import (
    ForgetLibrary,
    GetAccountRetrieval,
    GetLibraryRetrieval,
    GetVectorStoreState,
    ListModeRules,
    ListModes,
    RemoveModeRule,
    SaveModeRule,
    SetAccountRetrieval,
    SetLibraryRetrieval,
)
from exactdocs.retrieval.use_cases import (
    ForgetLibraryUseCase,
    GetAccountRetrievalUseCase,
    GetLibraryRetrievalUseCase,
    GetVectorStoreStateUseCase,
    ListModeRulesUseCase,
    ListModesUseCase,
    RemoveModeRuleUseCase,
    SaveModeRuleUseCase,
    SetAccountRetrievalUseCase,
    SetLibraryRetrievalUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ModeAdministration:
    """Mode settings and rules, the ports of ``RetrievalModule`` with the same names."""

    get_library_retrieval: GetLibraryRetrieval
    """A library's retrieval mode and the one its searches use now."""
    list_modes: ListModes
    """The retrieval modes the instance can run now (#730)."""
    set_library_retrieval: SetLibraryRetrieval
    """Sets or clears a library's retrieval mode."""
    forget_library: ForgetLibrary
    """Drops what retrieval keeps for a removed library."""
    get_vector_store_state: GetVectorStoreState
    """Whether the vector store can search, once an embedding model is configured."""
    get_account_retrieval: GetAccountRetrieval
    """An account's own default mode and the modes it may use (#731)."""
    set_account_retrieval: SetAccountRetrieval
    """Sets or clears an account's own default mode."""
    list_mode_rules: ListModeRules
    """The mode rules: which modes each role and group may use."""
    save_mode_rule: SaveModeRule
    """Sets the modes a role or a group may use."""
    remove_mode_rule: RemoveModeRule
    """Removes a role's or a group's stored mode rule."""

    @classmethod
    def build(cls, *, catalog: CatalogReads, policy: SearchPolicy, shared: Foundation) -> Self:
        """Build the mode administration.

        Saving or forgetting a library's settings forgets its cached agentic answers, whether the
        cache is on or off.

        Args:
            catalog: The libraries.
            policy: Library roles and each library's stored settings.
            shared: The modes, the providers and the agentic answer store.

        Returns:
            The use cases.
        """
        modes, answers, access = shared.modes, shared.caches.answers, policy.access
        return cls(
            get_library_retrieval=GetLibraryRetrievalUseCase(
                libraries=catalog.libraries, modes=modes, access=access
            ),
            list_modes=ListModesUseCase(modes=modes),
            set_library_retrieval=SetLibraryRetrievalUseCase(
                libraries=catalog.libraries,
                modes=modes,
                providers=shared.services.providers,
                answers=answers,
                access=access,
            ),
            forget_library=ForgetLibraryUseCase(
                library_modes=policy.library_modes, answers=answers
            ),
            get_vector_store_state=GetVectorStoreStateUseCase(modes=modes),
            get_account_retrieval=GetAccountRetrievalUseCase(modes=modes),
            set_account_retrieval=SetAccountRetrievalUseCase(modes=modes),
            list_mode_rules=ListModeRulesUseCase(modes=modes),
            save_mode_rule=SaveModeRuleUseCase(policy=modes.policy),
            remove_mode_rule=RemoveModeRuleUseCase(policy=modes.policy),
        )
