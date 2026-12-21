"""The record fields a builder reads, and the modules their annotations name."""

from archcheck.builders._records._classes import Records
from archcheck.builders._records._reads import field_reads

__all__ = ["Records", "field_reads"]
