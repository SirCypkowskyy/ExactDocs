"""Signing in with a password or through Cloudflare Access, and who the caller is."""

from exactdocs.identity.use_cases._sign_in._access import IdentifyAccessCallerUseCase
from exactdocs.identity.use_cases._sign_in._assembly import SignInUseCases
from exactdocs.identity.use_cases._sign_in._callers import (
    GetSessionStateUseCase,
    IdentifyCallerUseCase,
    IdentifyTokenUseCase,
)
from exactdocs.identity.use_cases._sign_in._local import (
    AuthenticateUseCase,
    CreateFirstAdminUseCase,
    GetSetupStateUseCase,
    SignInUseCase,
    SignOutUseCase,
)

__all__ = [
    "AuthenticateUseCase",
    "CreateFirstAdminUseCase",
    "GetSessionStateUseCase",
    "GetSetupStateUseCase",
    "IdentifyAccessCallerUseCase",
    "IdentifyCallerUseCase",
    "IdentifyTokenUseCase",
    "SignInUseCase",
    "SignInUseCases",
    "SignOutUseCase",
]
