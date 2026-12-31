"""Versioned normalized behavioral reports and architecture-specific adapters."""

import json
from dataclasses import dataclass

SCHEMA_VERSION = "srdc.behavior.v1"
OFFICIAL_ORDER = ("api", "drop", "registry", "files", "extensions", "directories", "strings")
DEVELOPMENT_ORDER = ("api", "files", "extensions", "registry", "directories", "drop", "strings")
FEATURE_ORDERS = {"official-reference": OFFICIAL_ORDER, "development": DEVELOPMENT_ORDER}
MAX_REPORT_BYTES = 64 * 1024
MAX_STREAM_BYTES = 8 * 1024


class ReportError(ValueError):
    def __init__(self, code, message, missing=()):
        super().__init__(message)
        self.code = code
        self.missing = missing


def unique_fields(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ReportError("invalid_report", "Duplicate report field")
        fields[name] = value
    return fields


@dataclass(frozen=True)
class BehavioralReport:
    """None denotes unavailable evidence; an empty string denotes observed inactivity."""

    streams: tuple[str | None, ...]

    @classmethod
    def from_json(cls, payload: bytes):
        if not isinstance(payload, bytes):
            raise ReportError("invalid_report", "Report must be UTF-8 JSON bytes")
        if len(payload) > MAX_REPORT_BYTES:
            raise ReportError("input_too_large", "Report exceeds the byte limit")
        try:
            report = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_fields)
        except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
            raise ReportError("invalid_report", "Expected a UTF-8 JSON report") from exc
        if not isinstance(report, dict) or set(report) != {"schema", "streams"}:
            raise ReportError("invalid_report", "Expected schema and streams fields")
        if report["schema"] != SCHEMA_VERSION:
            raise ReportError("unsupported_schema", "Unsupported report schema")
        fields = report["streams"]
        if not isinstance(fields, dict) or set(fields) - set(OFFICIAL_ORDER):
            raise ReportError("invalid_report", "Unexpected feature stream")
        streams = tuple(fields.get(name) for name in OFFICIAL_ORDER)
        for value in streams:
            if value is None:
                continue
            if not isinstance(value, str):
                raise ReportError("invalid_report", "Stream must be text or null")
            try:
                size = len(value.encode("utf-8"))
            except UnicodeError as exc:
                raise ReportError("invalid_report", "Stream contains invalid Unicode") from exc
            if size > MAX_STREAM_BYTES:
                raise ReportError("input_too_large", "Stream exceeds the byte limit")
        return cls(streams)

    def ordered(self, adapter: str) -> tuple[str, ...]:
        fields = dict(zip(OFFICIAL_ORDER, self.streams))
        missing = tuple(name for name in OFFICIAL_ORDER if fields[name] is None)
        if missing:
            raise ReportError("insufficient_evidence", "Some streams were not observed", missing)
        return tuple(fields[name] for name in FEATURE_ORDERS[adapter])
