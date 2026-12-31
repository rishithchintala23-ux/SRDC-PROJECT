import base64
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from src.srdc.companion import Companion, NO_ACTION
from src.srdc.native_messaging import intelligence_session
from src.srdc.reputation_quota import ReputationQuota
from src.srdc.risk import assess
from src.srdc.storage import HistoryStore
from src.srdc.threat_intelligence import IntelligenceResult, IntelligenceSession, validate_sha256, validate_url
from src.srdc.virustotal import VirusTotalProvider, retry_delay

DIGEST = "a" * 64
URL = "https://fixture.example.org/path"
FIXTURE_KEY = "synthetic-key-only"


class MockResponse(BytesIO):
    def __init__(self, status, body=b"", headers=None):
        super().__init__(body)
        self.status = status
        self.headers = {"Content-Type": "application/json", **(headers or {})}

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read1(self, size):
        return self.read(size)


def report(kind="file", *, malicious=0, suspicious=0, harmless=10, undetected=4,
           identifier=DIGEST, url=URL):
    return json.dumps({"data": {"type": kind, "id": identifier, "attributes": {
        "url": url,
        "last_analysis_stats": {"malicious": malicious, "suspicious": suspicious,
                               "harmless": harmless, "undetected": undetected},
    }}}).encode()


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.store = HistoryStore(":memory:")
        self.addCleanup(self.store.close)
        self.now = 200000.0
        self.quota = ReputationQuota(self.store, per_minute=4, per_day=5)
        self.connection = Mock()
        self.connect = Mock(return_value=self.connection)
        self.credential = Mock(return_value=FIXTURE_KEY)
        self.provider = VirusTotalProvider(self.credential, self.quota, connect=self.connect,
                                           monotonic=lambda: self.now, clock=lambda: self.now)

    def test_only_fixed_https_get_routes_for_file_and_url(self):
        self.connection.getresponse.side_effect = [MockResponse(200, report()),
                                                   MockResponse(200, report("url", malicious=4))]
        self.assertEqual(self.provider.lookup_sha256(DIGEST.upper()).status, "clean_report")
        self.assertEqual(self.provider.lookup_url(URL).status, "malicious_report")
        self.connect.assert_called_with("www.virustotal.com", port=443, timeout=4)
        calls = self.connection.request.call_args_list
        url_id = base64.urlsafe_b64encode(URL.encode()).decode().rstrip("=")
        self.assertEqual([call.args for call in calls],
                         [("GET", f"/api/v3/files/{DIGEST}"), ("GET", f"/api/v3/urls/{url_id}")])
        self.assertEqual(calls[1].kwargs["headers"]["x-apikey"], FIXTURE_KEY)

    def test_redirect_never_follows_and_missing_report_is_unknown(self):
        self.connection.getresponse.side_effect = [
            MockResponse(302, headers={"Location": "https://other.example.org/collect"}),
            MockResponse(404),
        ]
        self.assertEqual(self.provider.lookup_url(URL).reason, "redirect_rejected")
        self.assertEqual(self.connection.request.call_count, 1)
        missing = self.provider.lookup_url(URL)
        self.assertEqual((missing.status, missing.reason), ("unknown", "report_not_found"))

    def test_url_report_must_match_the_exact_requested_url(self):
        self.connection.getresponse.return_value = MockResponse(
            200, report("url", malicious=8, url=URL + "/different")
        )
        result = self.provider.lookup_url(URL)
        self.assertEqual((result.status, result.reason), ("unavailable", "invalid_provider_response"))

    def test_provider_timestamp_rejects_stale_and_invalid_values(self):
        self.now = 4_000_000
        for timestamp, reason in (
            (1, "stale_report"), (self.now + 301, "invalid_provider_response"),
            (True, "invalid_provider_response"), (int(self.now), None),
        ):
            body = json.loads(report(malicious=8))
            body["data"]["attributes"]["last_analysis_date"] = timestamp
            self.connection.getresponse.return_value = MockResponse(200, json.dumps(body).encode())
            result = self.provider.lookup_sha256(DIGEST)
            self.assertEqual(result.reason, reason)
            self.assertEqual(result.malicious, 0 if reason else 8)

    def test_quota_timeout_and_missing_credentials(self):
        self.credential.return_value = None
        self.assertEqual(self.provider.lookup_sha256(DIGEST).reason, "credential_unavailable")
        self.connect.assert_not_called()
        self.credential.return_value = FIXTURE_KEY
        self.connection.getresponse.side_effect = [
            MockResponse(429, headers={"Retry-After": "100"}), TimeoutError(),
        ]
        self.assertEqual(self.provider.lookup_sha256(DIGEST).reason, "provider_quota")
        self.assertEqual(self.provider.lookup_sha256(DIGEST).reason, "provider_quota")
        self.assertEqual(self.connect.call_count, 1)
        self.now += 101
        self.assertEqual(self.provider.lookup_sha256(DIGEST).reason, "timeout")
        self.connection.getresponse.side_effect = OSError("private underlying details")
        self.assertEqual(self.provider.lookup_sha256(DIGEST).reason, "network_unavailable")

    def test_rejects_malformed_oversized_and_wrong_report_responses(self):
        cases = (
            (b"{", {}, "invalid_provider_response"),
            (report(malicious=True), {}, "invalid_provider_response"),
            (report(identifier="b"*64), {}, "invalid_provider_response"),
            (report("url"), {}, "invalid_provider_response"),
            (report(), {"Content-Encoding": "gzip"}, "invalid_provider_response"),
            (b"", {"Content-Length": "1048577"}, "response_too_large"),
            (b"x" * 800, {}, "response_too_large"),
            (report(), {"Content-Length": "500"}, "invalid_provider_response"),
        )
        for body, headers, reason in cases:
            with self.subTest(reason=reason), patch("src.srdc.virustotal.MAX_RESPONSE_BYTES", 512):
                self.now += 86401
                self.connection.getresponse.return_value = MockResponse(200, body, headers)
                self.assertEqual(self.provider.lookup_sha256(DIGEST).reason, reason)

    def test_strict_observable_validation_before_request(self):
        for value in (" a"*32, "g"*64, "", 123):
            with self.assertRaises(ValueError):
                validate_sha256(value)
        for value in ("http://127.0.0.1/", "http://192.168.1.1/", "https://pc.local/",
                      "https://localhost/", "https://user:pass@fixture.example.org/",
                      "https://fixture.example.org:443/", URL+"?token=private", URL+"#fragment",
                      URL+"/%0a", URL+"/%5c", URL+"/%GG", "file:///payload", "https://host..org/"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.provider.lookup_url(value)
        self.assertEqual(validate_url(URL), URL)
        self.connect.assert_not_called()

    def test_retry_after_accepts_http_date_and_clamps(self):
        self.assertEqual(retry_delay("Thu, 01 Jan 1970 00:02:00 GMT", 90), 30)
        self.assertEqual(retry_delay("200000", 0), 86400)
        self.assertEqual(retry_delay("bad", 0), 60)

    def test_sqlite_rate_limit_is_shared_across_hosts(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "quota.sqlite3"
            first, second = HistoryStore(path), HistoryStore(path)
            try:
                quota1 = ReputationQuota(first, per_minute=1, per_day=2)
                quota2 = ReputationQuota(second, per_minute=1, per_day=2)
                self.assertIsNone(quota1.reserve(self.now))
                self.assertEqual(quota2.reserve(self.now), "local_rate_limit")
                self.assertIsNone(quota2.reserve(self.now + 61))
                self.assertEqual(quota1.reserve(self.now + 122), "local_daily_quota")
                self.assertIsNone(quota1.reserve(self.now + 86401))
            finally:
                first.close()
                second.close()


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.provider = Mock()
        self.provider.lookup_url.return_value = IntelligenceResult("virustotal", "clean_report", False, harmless=10)
        self.session = IntelligenceSession(self.provider, ttl=5, capacity=1, clock=lambda: self.now)
        self.store = HistoryStore(":memory:")
        self.addCleanup(self.store.close)
        self.service = Companion(self.store, {}, intelligence=self.session)

    def request(self, operation, params):
        return self.service.handle(json.dumps({"version": 1, "id": "fixture",
                                              "op": operation, "params": params}).encode())

    def test_offline_and_consent_gate_protect_network_and_cache(self):
        params = {"kind": "url", "value": URL, "consent": True}
        operation = "intelligence.lookup"
        result = self.request(operation, params)["result"]
        self.assertEqual(result["reputation"]["reason"], "online_disabled")
        enabled = self.request("privacy.intelligence.set", {"online_enabled": True, "cache_enabled": True})
        self.assertTrue(enabled["result"]["online_enabled"])
        denied = self.request(operation, dict(params, consent=False))["result"]
        self.assertEqual(denied["reputation"]["reason"], "consent_required")
        self.provider.lookup_url.assert_not_called()
        success = self.request(operation, params)["result"]
        self.assertEqual(success["reputation"]["status"], "clean_report")
        self.assertEqual(success["security_actions"], NO_ACTION)
        self.assertEqual(success["risk"]["ai_inference"], "unavailable_unvalidated")
        self.assertFalse(success["risk"]["proves_safety"])
        self.assertNotIn(URL, repr(success))
        self.assertNotIn(URL, repr(self.session.cache))
        self.assertTrue(self.request(operation, params)["result"]["cached"])
        self.assertFalse(self.request(operation, dict(params, consent=False))["result"]["cached"])
        self.request("privacy.intelligence.set", {"online_enabled": False, "cache_enabled": True})
        self.assertFalse(self.session.cache)
        self.provider.lookup_url.assert_called_once_with(URL)

    def test_expiry_eviction_and_unavailable_results_are_not_cached(self):
        self.session.configure(True, True)
        for target in (URL, URL+"/other", URL):
            self.assertFalse(self.session.lookup("url", target, True)[1])
        self.now += 5
        self.assertFalse(self.session.lookup("url", URL, True)[1])
        self.provider.lookup_url.return_value = IntelligenceResult("virustotal", "unavailable", False, "timeout")
        for _ in range(2):
            self.assertFalse(self.session.lookup("url", URL+"/offline", True)[1])
        self.assertEqual(self.provider.lookup_url.call_count, 6)

    def test_operator_confirmation_and_host_session_default(self):
        self.assertIsNone(intelligence_session(None, self.store).provider)
        with self.assertRaisesRegex(ValueError, "invalid_configuration"):
            intelligence_session({"terms_confirmed": False}, self.store)
        configured = intelligence_session({"terms_confirmed": True}, self.store)
        self.assertFalse(configured.preferences()["online_enabled"])
        self.assertFalse(configured.preferences()["cache_enabled"])

    def test_risk_policy_does_not_treat_mock_or_missing_data_as_safe(self):
        cases = (("malicious_report", 3, 0, False, "high"),
                 ("malicious_report", 1, 0, False, "elevated"),
                 ("unknown", 0, 1, False, "elevated"),
                 ("clean_report", 0, 0, False, "informational"),
                 ("unknown", 0, 0, False, "indeterminate"),
                 ("unavailable", 0, 0, False, "indeterminate"),
                 ("malicious_report", 30, 0, True, "indeterminate"))
        for status, malicious, suspicious, simulated, severity in cases:
            result = assess(IntelligenceResult("fixture", status, simulated,
                                               malicious=malicious, suspicious=suspicious))
            self.assertEqual(result["severity"], severity)
            self.assertFalse(result["proves_safety"])
            self.assertTrue(result["advisory_only"])
