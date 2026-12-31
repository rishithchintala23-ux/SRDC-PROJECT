"""Read-only VirusTotal v3 report provider with fixed-origin HTTPS."""

import base64
from email.utils import parsedate_to_datetime
from http.client import HTTPException, HTTPSConnection
import json
import re
import time

from .report import unique_fields
from .threat_intelligence import IntelligenceResult, validate_sha256, validate_url

HOST = "www.virustotal.com"
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_REPORT_AGE_SECONDS = 30 * 86400
VOTE_FIELDS = ("malicious", "suspicious", "harmless", "undetected")


class ProviderError(ValueError):
    pass


def reject_constant(_value):
    raise ProviderError("invalid_provider_response")


def unavailable(reason):
    return IntelligenceResult("virustotal", "unavailable", False, reason)


def retry_delay(value, now):
    if value is None or len(value) > 128:
        return 60
    if re.fullmatch(r"[0-9]{1,10}", value):
        seconds = int(value)
    else:
        try:
            seconds = parsedate_to_datetime(value).timestamp() - now
        except (ValueError, TypeError, OSError, OverflowError):
            return 60
    return max(1, min(seconds, 86400))


def read_report(response, deadline, clock):
    if response.getheader("Content-Encoding", "identity").lower() != "identity":
        raise ProviderError("invalid_provider_response")
    if response.getheader("Content-Type", "").split(";", 1)[0].lower().strip() != "application/json":
        raise ProviderError("invalid_provider_response")
    length = response.getheader("Content-Length")
    if length is not None and not re.fullmatch(r"[0-9]{1,10}", length):
        raise ProviderError("invalid_provider_response")
    if length is not None and int(length) > MAX_RESPONSE_BYTES:
        raise ProviderError("response_too_large")
    body = bytearray()
    while True:
        if clock() >= deadline:
            raise TimeoutError()
        part = response.read1(min(16384, MAX_RESPONSE_BYTES + 1 - len(body)))
        if not part:
            break
        body.extend(part)
        if len(body) > MAX_RESPONSE_BYTES:
            raise ProviderError("response_too_large")
    if clock() >= deadline:
        raise TimeoutError()
    if length is not None and len(body) != int(length):
        raise ProviderError("invalid_provider_response")
    return json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields,
                      parse_constant=reject_constant)


def parse_report(payload, kind, identifier, requested_url, now):
    try:
        data = payload["data"]
        if data["type"] != kind:
            raise ValueError()
        reported_id = validate_sha256(data["id"])
        if kind == "file" and reported_id != identifier:
            raise ValueError()
        attributes = data["attributes"]
        if kind == "url" and (requested_url is None or attributes["url"] != requested_url):
            raise ValueError()
        stats = attributes["last_analysis_stats"]
        analysis_date = attributes.get("last_analysis_date")
        if "last_analysis_date" in attributes and (
            type(analysis_date) is not int or not 0 < analysis_date <= now + 300
        ):
            raise ValueError()
        votes = {name: stats[name] for name in VOTE_FIELDS}
        if any(type(count) is not int or not 0 <= count <= 10000 for count in votes.values()):
            raise ValueError()
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderError("invalid_provider_response") from exc
    if analysis_date is not None and now - analysis_date > MAX_REPORT_AGE_SECONDS:
        return unavailable("stale_report")
    if votes["malicious"]:
        status = "malicious_report"
    elif votes["harmless"] and not votes["suspicious"]:
        status = "clean_report"
    else:
        status = "unknown"
    return IntelligenceResult("virustotal", status, False, **votes)


class VirusTotalProvider:
    def __init__(self, credential, quota, *, timeout=4, connect=HTTPSConnection,
                 monotonic=time.monotonic, clock=time.time):
        if type(timeout) is not int or not 1 <= timeout <= 8:
            raise ValueError("invalid_timeout")
        self.credential = credential
        self.quota = quota
        self.timeout = timeout
        self.connect = connect
        self.monotonic = monotonic
        self.clock = clock

    def lookup_sha256(self, digest):
        return self._lookup("file", "files", validate_sha256(digest))

    def lookup_url(self, url):
        requested = validate_url(url)
        encoded = base64.urlsafe_b64encode(requested.encode("ascii")).decode().rstrip("=")
        return self._lookup("url", "urls", encoded, requested)

    def _lookup(self, kind, collection, identifier, requested_url=None):
        try:
            api_key = self.credential()
        except OSError:
            return unavailable("credential_unavailable")
        if not isinstance(api_key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}", api_key):
            return unavailable("credential_unavailable")
        reason = self.quota.reserve(self.clock())
        if reason:
            return unavailable(reason)
        deadline = self.monotonic() + self.timeout
        connection = None
        try:
            # HTTPSConnection uses default certificate/hostname verification, no
            # environment proxy, and does not follow redirects.
            connection = self.connect(HOST, port=443, timeout=self.timeout)
            connection.request("GET", f"/api/v3/{collection}/{identifier}", headers={
                "x-apikey": api_key, "Accept": "application/json", "Accept-Encoding": "identity",
            })
            with connection.getresponse() as response:
                if self.monotonic() >= deadline:
                    raise TimeoutError()
                status = response.status
                if 300 <= status < 400:
                    return unavailable("redirect_rejected")
                if status == 404:
                    return IntelligenceResult("virustotal", "unknown", False, "report_not_found")
                if status == 429:
                    now = self.clock()
                    self.quota.defer(now + retry_delay(response.getheader("Retry-After"), now))
                    return unavailable("provider_quota")
                if status in (401, 403):
                    return unavailable("provider_access_denied")
                if status != 200:
                    return unavailable("provider_error")
                payload = read_report(response, deadline, self.monotonic)
                return parse_report(payload, kind, identifier, requested_url, self.clock())
        except TimeoutError:
            return unavailable("timeout")
        except ProviderError as exc:
            return unavailable(str(exc))
        except (ValueError, RecursionError):
            return unavailable("invalid_provider_response")
        except (OSError, HTTPException):
            return unavailable("network_unavailable")
        finally:
            if connection is not None:
                connection.close()
