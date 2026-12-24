"""OAuth2 authorization-code provider with PKCE and authenticated userinfo claims."""

from exactdocs.identity.adapters.driven.oauth2._answers import claim_strings, request_json, text
from exactdocs.identity.adapters.driven.oauth2._provider import OAuth2ClaimNames, OAuth2Provider

__all__ = ["OAuth2ClaimNames", "OAuth2Provider", "claim_strings", "request_json", "text"]
