"""Offline integration fixture. No production package imports this file."""

import base64
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import sys


def deny_network(event, _args):
    if event.startswith("socket."):
        raise RuntimeError("Network disabled in protocol fixture")


sys.addaudithook(deny_network)
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.srdc.companion import Companion
from src.srdc.file_hashing import open_grants
from src.srdc.native_messaging import run_transport, terminate_on_timeout
from src.srdc.reputation_quota import ReputationQuota
from src.srdc.storage import HistoryStore, utc_text
from src.srdc.threat_intelligence import IntelligenceSession
from src.srdc.virustotal import VirusTotalProvider
from contextlib import ExitStack

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


class HttpFixture(BytesIO):
    status = 200

    def getheader(self, name, default=None):
        return "application/json" if name == "Content-Type" else default

    def read1(self, size):
        return self.read(size)


class ConnectionFixture:
    def __init__(self, host, port, timeout):
        assert host == "www.virustotal.com" and port == 443 and timeout == 4

    def request(self, method, route, headers):
        assert method == "GET" and headers["Accept-Encoding"] == "identity"
        _, version, collection, identifier = route.removeprefix("/").split("/")
        assert version == "v3"
        attributes = {"last_analysis_date": int(NOW.timestamp()),
                      "last_analysis_stats": dict(malicious=0, suspicious=0, harmless=5, undetected=2)}
        if collection == "urls":
            url = base64.urlsafe_b64decode(identifier + "=" * (-len(identifier) % 4)).decode("ascii")
            assert url.startswith("https://fixture.example.org/")
            attributes["url"] = url
            attributes["last_analysis_stats"]["malicious"] = 3
            if url.endswith("/stale"):
                attributes["last_analysis_date"] -= 31 * 86400
            if url.endswith("/wrong"):
                attributes["url"] += "/different"
            identifier = "a" * 64
        else:
            assert collection == "files"
        data = {"type": "file" if collection == "files" else "url",
                "id": identifier, "attributes": attributes}
        self.response = HttpFixture(json.dumps({"data": data}).encode())

    def getresponse(self):
        return self.response

    def close(self):
        pass


def main():
    directory = Path(sys.argv[1])
    mode = sys.argv[2]
    if os.name == "nt":
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    with ExitStack() as stack:
        store = HistoryStore(directory / "fixture.sqlite3", clock=lambda: NOW)
        stack.callback(store.close)
        if mode == "retention":
            old = NOW - timedelta(days=8)
            store.clock = lambda: old
            store.update_settings(True, 7)
            store.record("old_fixture", utc_text(old), "simulated", "binary", "synthetic_fixture")
            store.clock = lambda: NOW
        provider = None if mode == "offline" else VirusTotalProvider(
            lambda: "fixture-only-unused-value", ReputationQuota(store),
            connect=ConnectionFixture, clock=NOW.timestamp)
        grants = open_grants({"fixture": str(directory / "harmless.txt")}, stack)
        service = Companion(store, grants, intelligence=IntelligenceSession(provider))
        return run_transport(sys.stdin.buffer, sys.stdout.buffer, service, terminate_on_timeout)


if __name__ == "__main__":
    sys.exit(main())
