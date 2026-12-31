"""Chrome Native Messaging host. Stdout carries framed responses only."""

import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import struct
import sys
from threading import Timer

from .companion import Companion, RequestError, decode_object, error_response
from .credentials import read_virustotal_key
from .file_hashing import HashError, local_path, open_grants
from .reputation_quota import ReputationQuota
from .storage import HistoryStore
from .threat_intelligence import IntelligenceSession
from .virustotal import VirusTotalProvider

MAX_REQUEST_BYTES = 96 * 1024
MAX_RESPONSE_BYTES = 64 * 1024
MAX_MESSAGES = 1000
MAX_CONFIG_BYTES = 16 * 1024
FRAME_IDLE_SECONDS = 60
REQUEST_SECONDS = 10
HEADER = struct.Struct("=I")
EXTENSION_ID = re.compile(r"[a-p]{32}")


def authorize_origin(origin, extension_ids):
    if (not isinstance(extension_ids, list) or not 1 <= len(extension_ids) <= 8
            or any(not isinstance(item, str) or not EXTENSION_ID.fullmatch(item)
                   for item in extension_ids)):
        raise RequestError("invalid_configuration")
    if origin not in {f"chrome-extension://{item}/" for item in extension_ids}:
        raise RequestError("origin_denied")


def read_exact(stream, size, allow_eof=False):
    data = bytearray()
    while len(data) < size:
        chunk = stream.read(size - len(data))
        if not chunk:
            if allow_eof and not data:
                return None
            raise RequestError("truncated_frame")
        data.extend(chunk)
    return bytes(data)


def read_frame(stream):
    header = read_exact(stream, HEADER.size, allow_eof=True)
    if header is None:
        return None
    size, = HEADER.unpack(header)
    if not 1 <= size <= MAX_REQUEST_BYTES:
        raise RequestError("invalid_frame_size")
    return read_exact(stream, size)


def write_frame(stream, response):
    encoded = json.dumps(response, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
    if len(encoded) > MAX_RESPONSE_BYTES:
        encoded = json.dumps(error_response(None, "response_too_large")).encode()
    stream.write(HEADER.pack(len(encoded)))
    stream.write(encoded)
    stream.flush()


@contextmanager
def noop_deadline(_seconds):
    yield


@contextmanager
def terminate_on_timeout(seconds):
    # A stalled pipe or OS read cannot be cancelled reliably with a thread.
    # This timer is used only in the dedicated host process.
    timer = Timer(seconds, os._exit, args=(124,))
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        timer.join()


def run_transport(reader, writer, service, deadline=noop_deadline):
    try:
        for _ in range(MAX_MESSAGES):
            try:
                with deadline(FRAME_IDLE_SECONDS):
                    payload = read_frame(reader)
            except RequestError as exc:
                with deadline(REQUEST_SECONDS):
                    write_frame(writer, error_response(None, exc.code))
                return 1
            if payload is None:
                return 0
            with deadline(REQUEST_SECONDS):
                write_frame(writer, service.handle(payload))
        return 0
    except OSError:
        return 1


def log_event(event, operation, outcome):
    # All three values come from fixed host code or validated operation names.
    print(json.dumps({"event": event, "operation": operation, "outcome": outcome}),
          file=sys.stderr, flush=True)


def load_host_config(path):
    path = local_path(path)
    details = path.stat()
    if not stat.S_ISREG(details.st_mode) or details.st_size > MAX_CONFIG_BYTES:
        raise RequestError("invalid_configuration")
    with path.open("rb") as stream:
        payload = stream.read(MAX_CONFIG_BYTES + 1)
    if len(payload) > MAX_CONFIG_BYTES:
        raise RequestError("invalid_configuration")
    data = decode_object(payload)
    required = {"extension_ids", "database", "file_grants"}
    if (not required <= data.keys() <= required | {"virustotal"}
            or not isinstance(data["database"], str)):
        raise RequestError("invalid_configuration")
    return data


def intelligence_session(config, store):
    if config is None:
        return IntelligenceSession()
    fields = {"terms_confirmed", "requests_per_minute", "requests_per_day", "timeout_seconds",
              "cache_seconds", "cache_entries"}
    if (not isinstance(config, dict) or config.keys() - fields
            or config.get("terms_confirmed") is not True):
        raise RequestError("invalid_configuration")
    capacity = config.get("cache_entries", 64)
    ttl = config.get("cache_seconds", 300)
    if type(capacity) is not int or type(ttl) is not int:
        raise RequestError("invalid_configuration")
    quota = ReputationQuota(store, per_minute=config.get("requests_per_minute", 4),
                            per_day=config.get("requests_per_day", 500))
    provider = VirusTotalProvider(read_virustotal_key, quota, timeout=config.get("timeout_seconds", 4))
    return IntelligenceSession(provider, ttl=ttl, capacity=capacity)


def database_path(value):
    path = Path(value)
    local_path(path.parent)
    if not path.is_absolute() or path.suffix != ".sqlite3" or len(str(path)) > 1024:
        raise RequestError("invalid_configuration")
    try:
        details = local_path(path).stat()
    except FileNotFoundError:
        return path
    if not stat.S_ISREG(details.st_mode):
        raise RequestError("invalid_configuration")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--parent-window", type=int)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    if os.name == "nt":
        import msvcrt

        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    try:
        with ExitStack() as stack:
            with terminate_on_timeout(REQUEST_SECONDS):
                config = load_host_config(args.config)
                authorize_origin(args.origin, config["extension_ids"])
                grants = open_grants(config["file_grants"], stack)
                store = HistoryStore(database_path(config["database"]))
                stack.callback(store.close)
                intelligence = intelligence_session(config.get("virustotal"), store)
            return run_transport(sys.stdin.buffer, sys.stdout.buffer,
                                 Companion(store, grants, log_event, intelligence=intelligence),
                                 terminate_on_timeout)
    except (RequestError, HashError, sqlite3.Error, OSError, ValueError):
        log_event("startup", "host", "startup_rejected")
        return 1


if __name__ == "__main__":
    sys.exit(main())
