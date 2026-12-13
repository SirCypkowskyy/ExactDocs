"""Prove that a change only moved top-level statements between modules."""

from moveproof._prove import prove
from moveproof.models import Finding, Verdict

__all__ = ["Finding", "Verdict", "prove"]
