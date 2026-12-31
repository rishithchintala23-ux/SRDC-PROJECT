"""Offline threat intelligence seam. Provider replies carry no verdict."""

from dataclasses import dataclass
import re
from typing import Protocol


@dataclass(frozen=True)
class IntelligenceResult:
    provider: str
    status: str
    simulated: bool


class ThreatIntelligenceProvider(Protocol):
    def lookup_sha256(self, digest: str) -> IntelligenceResult:
        """Look up a digest only under a separately authorized policy."""


class MockThreatIntelligence:
    def lookup_sha256(self, digest: str) -> IntelligenceResult:
        if not isinstance(digest, str) or not re.fullmatch(r"[A-Fa-f0-9]{64}", digest):
            raise ValueError("Invalid SHA-256 digest")
        return IntelligenceResult("mock", "no_lookup_performed", True)
