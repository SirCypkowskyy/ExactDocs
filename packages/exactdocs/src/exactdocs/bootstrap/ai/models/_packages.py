"""What a profile's calls need installed, read from the packages alone."""

import importlib.util

from exactdocs.retrieval.models import AnthropicPlatform, AzureAuth, ProviderKind, ProviderProfile


def installed(module: str) -> bool:
    """Tell whether a module could be imported, without importing it.

    Args:
        module: The dotted module name.

    Returns:
        True when it is installed.
    """
    try:
        return importlib.util.find_spec(module) is not None
    except ModuleNotFoundError:  # its parent package is missing
        return False


def required_modules(profile: ProviderProfile) -> list[tuple[str, str]]:
    """List the modules a profile's calls import, each with what to install for it.

    Args:
        profile: The profile.

    Returns:
        ``(module, what to install)`` pairs.
    """
    extra = "install exactdocs[ai] (uvx --from 'exactdocs[ai]' exactdocs, or the -ai image)"
    needs = [
        ("pydantic_ai", extra),
        ("openai", extra),
        ("anthropic", extra),
        ("google.genai", extra),
    ]
    if profile.auth is AzureAuth.ENTRA:
        needs.append(("azure.identity", extra))
    if profile.kind is ProviderKind.ANTHROPIC and (
        profile.anthropic_platform is AnthropicPlatform.BEDROCK
    ):
        why = (
            "Claude on Bedrock needs boto3, which the images do not include: "
            "uvx --from 'exactdocs[ai]' --with 'anthropic[bedrock]' exactdocs, or reach it "
            "through a LiteLLM gateway"
        )
        needs.append(("boto3", why))
    return needs
