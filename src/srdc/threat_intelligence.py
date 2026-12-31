"""Observable validation, reputation provider interface and volatile caching."""

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import re
import time
from typing import Protocol
from urllib.parse import urlsplit

SHA256 = re.compile(r"[A-Fa-f0-9]{64}")
DNS_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")
URL_CHARS = re.compile(r"[A-Za-z0-9:/._~!$&'()*+,;=@%+-]{1,2048}")


def validate_sha256(value):
    if not isinstance(value, str) or not SHA256.fullmatch(value):
        raise ValueError("invalid_sha256")
    return value.lower()


def validate_url(value):
    # This is a strict privacy-oriented subset, not a general-purpose URL sanitizer.
    if (not isinstance(value, str) or not URL_CHARS.fullmatch(value)
            or not value.startswith(("http://", "https://"))
            or re.search(r"%(?![a-fA-F0-9]{2})|%(?:[01][a-fA-F0-9]|7f|5c)", value, re.I)):
        raise ValueError("invalid_url")
    parts = urlsplit(value)
    host = parts.hostname
    if (not host or len(host) > 253 or parts.netloc.lower() != host
            or not all(DNS_LABEL.fullmatch(label) for label in host.split("."))
            or "." not in host or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]{2,59}", host.rsplit(".", 1)[1])
            or host.rsplit(".", 1)[1] in {"local", "localhost", "internal", "lan", "home", "onion", "test", "invalid", "example", "arpa"}
            or (parts.path and not parts.path.startswith("/"))):
        raise ValueError("invalid_url")
    return value


@dataclass(frozen=True)
class IntelligenceResult:
    provider: str
    status: str
    simulated: bool
    reason: str | None = None
    malicious: int = 0
    suspicious: int = 0
    harmless: int = 0
    undetected: int = 0


class ThreatIntelligenceProvider(Protocol):
    def lookup_sha256(self, digest: str) -> IntelligenceResult: ...
    def lookup_url(self, url: str) -> IntelligenceResult: ...


class MockThreatIntelligence:
    def lookup_sha256(self, digest: str) -> IntelligenceResult:
        validate_sha256(digest)
        return IntelligenceResult("mock", "no_lookup_performed", True)

    def lookup_url(self, url: str) -> IntelligenceResult:
        validate_url(url)
        return IntelligenceResult("mock", "no_lookup_performed", True)


class IntelligenceSession:
    """Both session opt-in and observable-specific consent are required."""

    def __init__(self, provider=None, *, ttl=300, capacity=64, clock=time.monotonic):
        if not 1 <= ttl <= 3600 or not 1 <= capacity <= 256:
            raise ValueError("invalid_cache_limits")
        self.provider = provider
        self.clock = clock
        self.ttl = ttl
        self.capacity = capacity
        self.online_enabled = False
        self.cache_enabled = False
        self.cache = OrderedDict()

    def preferences(self):
        return {"online_enabled": self.online_enabled, "cache_enabled": self.cache_enabled,
                "provider_configured": self.provider is not None, "scope": "host_session"}

    def configure(self, online, cache):
        self.online_enabled = online
        self.cache_enabled = online and cache
        if not self.cache_enabled:
            self.cache.clear()
        return self.preferences()

    def lookup(self, kind, value, consent):
        if kind == "sha256":
            target = validate_sha256(value)
        elif kind == "url":
            target = validate_url(value)
        else:
            raise ValueError("invalid_observable_type")
        if not self.online_enabled:
            return IntelligenceResult("none", "unavailable", False, "online_disabled"), False
        if consent is not True:
            return IntelligenceResult("none", "unavailable", False, "consent_required"), False
        if self.provider is None:
            return IntelligenceResult("none", "unavailable", False, "provider_not_configured"), False
        key = hashlib.sha256(f"{kind}:{target}".encode("ascii")).digest()
        now = self.clock()
        if self.cache_enabled:
            for expired in [key for key, (until, _) in self.cache.items() if until <= now]:
                del self.cache[expired]
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key][1], True
        lookup = self.provider.lookup_sha256 if kind == "sha256" else self.provider.lookup_url
        result = lookup(target)
        if self.cache_enabled and not result.simulated and result.status in (
            "unknown", "clean_report", "malicious_report",
        ):
            self.cache[key] = (self.clock() + self.ttl, result)
            if len(self.cache) > self.capacity:
                self.cache.popitem(last=False)
        return result, False
