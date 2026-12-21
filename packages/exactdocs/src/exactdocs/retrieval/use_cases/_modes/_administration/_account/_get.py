"""Read an account's own default mode and the modes it may use."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import AccountRetrievalOut, GetAccountRetrievalQuery
from exactdocs.retrieval.use_cases._modes._administration._account._retrieval import (
    account_retrieval,
)
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAccountRetrievalUseCase:
    """Implements ``ports.driving.GetAccountRetrieval``."""

    modes: RetrievalModes
    """The instance's modes and the mode policy."""

    async def __call__(self, query: GetAccountRetrievalQuery) -> AccountRetrievalOut:
        """Read the account's own mode and the modes it may use.

        Args:
            query: The account.

        Returns:
            Its own mode, the effective mode and each mode's state.
        """
        return await account_retrieval(self.modes, query.account)
