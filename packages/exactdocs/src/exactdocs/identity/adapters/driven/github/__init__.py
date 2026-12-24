"""GitHub OAuth App provider, including Enterprise Server and data-residency Cloud."""

from exactdocs.identity.adapters.driven.github._provider import GithubProvider, github_api_url

__all__ = ["GithubProvider", "github_api_url"]
