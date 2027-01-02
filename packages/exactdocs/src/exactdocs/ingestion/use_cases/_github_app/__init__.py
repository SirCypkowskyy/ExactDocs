"""The instance's GitHub Apps: saying what they are, and connecting, creating and removing it."""

from exactdocs.ingestion.use_cases._github_app._connect import ConnectGitHubAppUseCase
from exactdocs.ingestion.use_cases._github_app._describe import ListGitHubAppsUseCase
from exactdocs.ingestion.use_cases._github_app._installation import CheckAppInstallationUseCase
from exactdocs.ingestion.use_cases._github_app._remove import RemoveGitHubAppUseCase
from exactdocs.ingestion.use_cases._github_app._repositories import ListAppRepositoriesUseCase
from exactdocs.ingestion.use_cases._github_app._setup import (
    FinishGitHubAppSetupUseCase,
    StartGitHubAppSetupUseCase,
)

__all__ = [
    "CheckAppInstallationUseCase",
    "ConnectGitHubAppUseCase",
    "FinishGitHubAppSetupUseCase",
    "ListAppRepositoriesUseCase",
    "ListGitHubAppsUseCase",
    "RemoveGitHubAppUseCase",
    "StartGitHubAppSetupUseCase",
]
