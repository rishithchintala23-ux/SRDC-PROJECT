"""Version 1 companion request dispatch and advisory risk responses."""

from dataclasses import asdict
import json
import re
import sqlite3
import uuid

from .file_hashing import HashError
from .inference import BINARY_LABELS, FAMILY_LABELS, Classifier, ClassifierConfig, MockInferenceEngine
from .report import unique_fields
from .risk import assess
from .storage import MAX_RETENTION_DAYS, utc_text
from .threat_intelligence import IntelligenceSession

VERSION = 1
ID_FORMAT = re.compile(r"[A-Za-z0-9_-]{1,64}")
MODEL_STATES = {"real": "unavailable_unvalidated", "mock": "available_simulated"}
OPERATIONS = {
    "health", "service.info", "model.availability", "behavior.analyze", "file.sha256",
    "history.list", "history.clear", "privacy.get", "privacy.set",
    "privacy.intelligence.get", "privacy.intelligence.set", "intelligence.lookup",
}
NO_ACTION = {
    "block": False, "delete": False, "quarantine": False,
    "release_download": False, "security_alert": False,
}


class RequestError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def reject_constant(_value):
    raise RequestError("invalid_json")


def decode_object(payload):
    try:
        value = json.loads(payload.decode("utf-8"), object_pairs_hook=unique_fields,
                           parse_constant=reject_constant)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise RequestError("invalid_json") from exc
    if not isinstance(value, dict):
        raise RequestError("invalid_request")
    return value


def error_response(request_id, code):
    return {"version": VERSION, "id": request_id, "ok": False, "error": {"code": code}}


def require_keys(params, *keys):
    if params.keys() != set(keys):
        raise RequestError("invalid_params")


class Companion:
    def __init__(self, store, grants, log=lambda _event, _operation, _outcome: None, *, intelligence=None):
        self.store = store
        self.grants = grants
        self.log = log
        self.intelligence = intelligence if intelligence is not None else IntelligenceSession()
        engine = MockInferenceEngine()
        self.classifiers = {
            "binary": Classifier(ClassifierConfig("binary", "official-reference", BINARY_LABELS), engine),
            "family": Classifier(ClassifierConfig("family", "official-reference", FAMILY_LABELS), engine),
        }

    def handle(self, payload):
        request_id = None
        operation = "invalid"
        try:
            request = decode_object(payload)
            identifier = request.get("id")
            if not isinstance(identifier, str) or not ID_FORMAT.fullmatch(identifier):
                raise RequestError("invalid_request")
            request_id = identifier
            if request.keys() != {"version", "id", "op", "params"}:
                raise RequestError("invalid_request")
            if type(request["version"]) is not int or request["version"] != VERSION:
                raise RequestError("unsupported_version")
            if not isinstance(request["op"], str) or request["op"] not in OPERATIONS:
                raise RequestError("unknown_operation")
            operation = request["op"]
            if not isinstance(request["params"], dict):
                raise RequestError("invalid_params")
            result = self.dispatch(operation, request["params"])
        except (RequestError, HashError) as exc:
            response = error_response(request_id, exc.code)
        except sqlite3.OperationalError as exc:
            code = getattr(exc, "sqlite_errorcode", 0) & 0xff
            response = error_response(request_id, "storage_busy" if code in (5, 6) else "storage_error")
        except sqlite3.Error:
            response = error_response(request_id, "storage_error")
        except OSError:
            response = error_response(request_id, "local_io_error")
        except (ValueError, RecursionError):
            response = error_response(request_id, "invalid_params")
        else:
            self.log("request", operation, "ok")
            return {"version": VERSION, "id": request_id, "ok": True, "result": result}
        self.log("request", operation, response["error"]["code"])
        return response

    def dispatch(self, operation, params):
        if operation == "behavior.analyze":
            return self.analyze(params)
        if operation == "intelligence.lookup":
            require_keys(params, "kind", "value", "consent")
            if type(params["consent"]) is not bool:
                raise RequestError("invalid_params")
            evidence, cached = self.intelligence.lookup(params["kind"], params["value"], params["consent"])
            return {"reputation": asdict(evidence), "cached": cached, "risk": assess(evidence),
                    "security_actions": dict(NO_ACTION)}
        if operation == "privacy.intelligence.set":
            require_keys(params, "online_enabled", "cache_enabled")
            if any(type(value) is not bool for value in params.values()):
                raise RequestError("invalid_params")
            return self.intelligence.configure(params["online_enabled"], params["cache_enabled"])
        if operation == "file.sha256":
            require_keys(params, "grant_id")
            grant = params["grant_id"]
            if not isinstance(grant, str) or grant not in self.grants:
                raise RequestError("file_not_authorized")
            return self.grants[grant].calculate()
        if operation == "history.list":
            require_keys(params, "limit")
            limit = params["limit"]
            if type(limit) is not int or not 1 <= limit <= 100:
                raise RequestError("invalid_params")
            return {"scans": self.store.history(limit)}
        if operation == "privacy.set":
            require_keys(params, "history_enabled", "retention_days")
            enabled, days = params["history_enabled"], params["retention_days"]
            if type(enabled) is not bool or type(days) is not int or not 1 <= days <= MAX_RETENTION_DAYS:
                raise RequestError("invalid_params")
            return self.store.update_settings(enabled, days)
        require_keys(params)
        if operation == "health":
            return {"status": "ready"}
        if operation == "service.info":
            return {"name": "srdc-companion", "transport": "native_messaging", "contract_version": VERSION,
                    "operations": sorted(OPERATIONS), "security_actions": dict(NO_ACTION)}
        if operation == "model.availability":
            return dict(MODEL_STATES)
        if operation == "privacy.intelligence.get":
            return self.intelligence.preferences()
        if operation == "history.clear":
            self.store.clear()
            return {"cleared": True}
        return self.store.settings()

    def analyze(self, params):
        require_keys(params, "mode", "task", "evidence_source", "report")
        task, source = params["task"], params["evidence_source"]
        if (not isinstance(task, str) or task not in self.classifiers
                or source not in ("synthetic_fixture", "imported_behavior_report")
                or not isinstance(params["report"], dict)):
            raise RequestError("invalid_params")
        if params["mode"] == "real":
            raise RequestError("model_unavailable")
        if params["mode"] != "mock":
            raise RequestError("invalid_params")
        payload = json.dumps(params["report"], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        prediction = self.classifiers[task].classify(payload)
        status = prediction["status"]
        if status not in ("ok", "insufficient_evidence"):
            raise RequestError(status)
        scan_id = uuid.uuid4().hex
        timestamp = utc_text(self.store.clock())
        scan_status = "simulated" if status == "ok" else "insufficient_evidence"
        recorded = self.store.record(scan_id, timestamp, scan_status, task, source)
        # Keep UI output about the simulation. Do not forward class labels or scores
        # into the extension protocol where they might be mistaken for a verdict.
        return {
            "scan_id": scan_id, "timestamp": timestamp, "status": scan_status, "task": task,
            "evidence_source": source, "simulated": True, "engine": prediction["engine"],
            "notice": prediction["notice"], "missing_streams": prediction.get("error", {}).get("missing_streams", []),
            "history_recorded": recorded, "security_actions": dict(NO_ACTION),
        }
