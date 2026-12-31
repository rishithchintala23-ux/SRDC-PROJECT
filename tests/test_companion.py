import hashlib
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from src.srdc import native_messaging as native
from src.srdc.companion import Companion, NO_ACTION, RequestError
from src.srdc.file_hashing import HashError, open_grants
from src.srdc.report import OFFICIAL_ORDER, SCHEMA_VERSION
from src.srdc.storage import HistoryStore
from src.srdc.threat_intelligence import MockThreatIntelligence


def request(op, params=None, **overrides):
    body = {"version": 1, "id": "fixture_1", "op": op, "params": {} if params is None else params}
    body.update(overrides)
    return json.dumps(body).encode()


def framed(payload):
    return native.HEADER.pack(len(payload)) + payload


def response(stream):
    return json.loads(native.read_frame(stream))


def analysis(**overrides):
    params = {"mode": "mock", "task": "binary", "evidence_source": "synthetic_fixture",
              "report": {"schema": SCHEMA_VERSION,
                         "streams": dict.fromkeys(OFFICIAL_ORDER, "synthetic trace")}}
    params.update(overrides)
    return params


class CompanionTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.store = HistoryStore(":memory:", clock=lambda: self.now)
        self.addCleanup(self.store.close)
        self.events = []
        self.service = Companion(self.store, {}, lambda *fields: self.events.append(fields))

    def call(self, op, params=None, **overrides):
        return self.service.handle(request(op, params, **overrides))

    def test_versioned_health_info_and_availability(self):
        self.assertEqual(self.call("health")["result"], {"status": "ready"})
        self.assertEqual(self.call("service.info")["result"]["security_actions"], NO_ACTION)
        result = self.call("model.availability")["result"]
        self.assertEqual(result, {"mock": "available_simulated", "real": "unavailable_unvalidated"})
        self.assertEqual(self.call("behavior.analyze", analysis(mode="real"))["error"]["code"],
                         "model_unavailable")

    def test_malformed_request_does_not_echo_contents_to_logs(self):
        for message, code in ((b'{"id":"hidden","id":"duplicate"}', "invalid_json"),
                              (b'{"version":NaN}', "invalid_json"), (b"\xff", "invalid_json"),
                              (b"[]", "invalid_request")):
            self.assertEqual(self.service.handle(message)["error"]["code"], code)
        self.assertEqual(self.call("health", version=True)["error"]["code"], "unsupported_version")
        self.assertEqual(self.call("health", params=[], id="SECRET")["error"]["code"], "invalid_params")
        self.assertEqual(self.call("file.sha256", {"path": "SECRET"})["error"]["code"], "invalid_params")
        self.assertEqual(self.call("unknown_SECRET")["error"]["code"], "unknown_operation")
        self.assertNotIn("SECRET", repr(self.events))

    def test_mock_results_cannot_supply_verdicts_or_actions(self):
        for task in ("binary", "family"):
            result = self.call("behavior.analyze", analysis(task=task))["result"]
            self.assertEqual(result["status"], "simulated")
            self.assertTrue(result["simulated"])
            self.assertFalse(any(result["security_actions"].values()))
            self.assertTrue({"label", "class_id", "scores", "verdict"}.isdisjoint(result))
        missing = analysis(report={"schema": SCHEMA_VERSION, "streams": {"api": ""}})
        result = self.call("behavior.analyze", missing)["result"]
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertIn("registry", result["missing_streams"])
        self.assertNotIn("api", result["missing_streams"])
        self.assertEqual(self.call("history.list", {"limit": 5})["result"]["scans"], [])

    def test_history_opt_in_retention_and_clear(self):
        self.assertEqual(self.call("privacy.get")["result"], {"history_enabled": False, "retention_days": 7})
        settings = {"history_enabled": True, "retention_days": 1}
        self.assertTrue(self.call("privacy.set", settings)["ok"])
        scan = self.call("behavior.analyze", analysis(evidence_source="imported_behavior_report"))["result"]
        self.assertTrue(scan["history_recorded"])
        rows = self.call("history.list", {"limit": 1})["result"]["scans"]
        self.assertEqual(rows[0]["scan_id"], scan["scan_id"])
        self.assertEqual(rows[0]["timestamp"], scan["timestamp"])
        self.assertEqual(rows[0]["evidence_source"], "imported_behavior_report")
        self.assertNotIn("synthetic trace", repr(rows))
        self.now += timedelta(days=1)
        self.assertEqual(self.call("history.list", {"limit": 5})["result"]["scans"], [])
        self.call("behavior.analyze", analysis())
        self.assertTrue(self.call("history.clear")["result"]["cleared"])
        self.assertEqual(self.call("history.list", {"limit": 5})["result"]["scans"], [])
        self.call("behavior.analyze", analysis())
        self.call("privacy.set", dict(settings, history_enabled=False))
        self.assertEqual(self.call("history.list", {"limit": 5})["result"]["scans"], [])
        self.assertEqual(self.call("privacy.set", dict(settings, retention_days=True))["error"]["code"],
                         "invalid_params")

    def test_history_row_limit_and_database_persistence(self):
        with tempfile.TemporaryDirectory() as temporary:
            db = str(Path(temporary, "history.sqlite3"))
            store = HistoryStore(db)
            try:
                store.update_settings(True, 7)
                with patch("src.srdc.storage.HISTORY_LIMIT", 2):
                    for scan_id in ("first", "second", "third"):
                        store.record(scan_id, "9999-01-01T00:00:00.000Z", "simulated",
                                     "binary", "synthetic_fixture")
            finally:
                store.close()
            reopened = HistoryStore(db)
            try:
                self.assertTrue(reopened.settings()["history_enabled"])
                self.assertEqual([row["scan_id"] for row in reopened.history(10)], ["third", "second"])
            finally:
                reopened.close()

    def test_locked_database_reports_status_without_exception_details(self):
        with patch.object(self.store, "history", side_effect=sqlite3.OperationalError("SECRET")):
            result = self.call("history.list", {"limit": 1})
        self.assertEqual(result["error"]["code"], "storage_error")
        self.assertNotIn("SECRET", repr(result))

    def test_hash_grants_only_and_changed_file(self):
        with tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
            path = Path(temporary, "sensitive-path.txt")
            payload = b"harmless" * 50000
            path.write_bytes(payload)
            self.service.grants = open_grants({"approved": str(path)}, stack)
            result = self.call("file.sha256", {"grant_id": "approved"})["result"]
            self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertEqual(result["bytes"], len(payload))
            self.assertNotIn(str(path), repr(result))
            self.assertEqual(self.call("file.sha256", {"grant_id": str(path)})["error"]["code"],
                             "file_not_authorized")
            with path.open("ab") as handle:
                handle.write(b"changed")
            self.assertEqual(self.call("file.sha256", {"grant_id": "approved"})["error"]["code"],
                             "file_changed")

    def test_grant_rejects_unbounded_or_non_regular_input(self):
        with tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
            path = Path(temporary, "fixture.txt")
            path.write_bytes(b"test")
            with patch("src.srdc.file_hashing.MAX_FILE_BYTES", 2):
                with self.assertRaisesRegex(HashError, "file_too_large"):
                    open_grants({"fixture": str(path)}, stack)
            for name in (temporary, "fixture.txt"):
                with self.assertRaises(HashError):
                    open_grants({"fixture": name}, stack)

    def test_mock_threat_intelligence_never_returns_a_verdict(self):
        lookup = MockThreatIntelligence().lookup_sha256("0" * 64)
        self.assertTrue(lookup.simulated)
        self.assertEqual(lookup.status, "no_lookup_performed")
        self.assertFalse(hasattr(lookup, "verdict"))


class NativeMessagingTests(unittest.TestCase):
    def test_extension_origin_allowlist_is_exact(self):
        good = "a" * 32
        native.authorize_origin(f"chrome-extension://{good}/", [good])
        for value in (f"chrome-extension://{good}", f"https://{good}/", f"chrome-extension://{good}/other"):
            with self.assertRaisesRegex(RequestError, "origin_denied"):
                native.authorize_origin(value, [good])
        with self.assertRaisesRegex(RequestError, "invalid_configuration"):
            native.authorize_origin(f"chrome-extension://{good}/", ["*"])

    def test_transport_handles_partial_reads_and_multiple_frames(self):
        class Fragmented(BytesIO):
            def read(self, size=-1):
                return super().read(min(size, 2))

        storage = HistoryStore(":memory:")
        self.addCleanup(storage.close)
        incoming = Fragmented(framed(request("health")) + framed(b"malformed") +
                              framed(request("service.info", id="fixture_2")))
        outgoing = BytesIO()
        self.assertEqual(native.run_transport(incoming, outgoing, Companion(storage, {})), 0)
        outgoing.seek(0)
        self.assertEqual(response(outgoing)["result"]["status"], "ready")
        self.assertEqual(response(outgoing)["error"]["code"], "invalid_json")
        self.assertEqual(response(outgoing)["id"], "fixture_2")
        self.assertIsNone(native.read_frame(outgoing))

    def test_invalid_frame_sizes_and_truncated_frames_close_transport(self):
        for payload, code in ((native.HEADER.pack(native.MAX_REQUEST_BYTES + 1), "invalid_frame_size"),
                              (native.HEADER.pack(0), "invalid_frame_size"),
                              (b"\x01", "truncated_frame"),
                              (native.HEADER.pack(10) + b"ab", "truncated_frame")):
            outgoing = BytesIO()
            self.assertEqual(native.run_transport(BytesIO(payload), outgoing, None), 1)
            outgoing.seek(0)
            self.assertEqual(response(outgoing)["error"]["code"], code)

    def test_native_host_stdio_and_denied_origin_do_not_require_registry(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            config = root / "host.json"
            database = root / "host.sqlite3"
            extension_id = "c" * 32
            config.write_text(json.dumps({"extension_ids": [extension_id],
                                          "database": str(database), "file_grants": {}}))
            command = [sys.executable, "-B", "-m", "src.srdc.native_messaging", "--config", str(config)]
            denied = subprocess.run([*command, f"chrome-extension://{'d' * 32}/"],
                                    input=b"", capture_output=True, timeout=15)
            self.assertEqual(denied.returncode, 1)
            self.assertFalse(database.exists())
            self.assertEqual(denied.stdout, b"")
            allowed = subprocess.run([*command, f"chrome-extension://{extension_id}/",
                                      "--parent-window=0"], input=framed(request("health")),
                                     capture_output=True, timeout=15, check=True)
            self.assertEqual(response(BytesIO(allowed.stdout))["result"]["status"], "ready")
            self.assertEqual(json.loads(allowed.stderr)["operation"], "health")
            self.assertNotIn(str(database).encode(), allowed.stderr)

    def test_watchdog_terminates_only_dedicated_child(self):
        code = ("import time; from src.srdc.native_messaging import terminate_on_timeout\n"
                "with terminate_on_timeout(0.05): time.sleep(5)")
        process = subprocess.run([sys.executable, "-B", "-c", code], timeout=10)
        self.assertEqual(process.returncode, 124)
