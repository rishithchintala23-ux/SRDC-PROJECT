"""Hash only handles authorized by the local operator at host startup."""

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
import time

MAX_FILE_BYTES = 128 * 1024**2
MAX_GRANTS = 8
CHUNK_BYTES = 256 * 1024
HASH_SECONDS = 5


class HashError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def local_path(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise HashError("file_not_authorized")
    if os.name == "nt":
        from ctypes import windll

        # Exclude UNC/device paths, alternate data streams and non-fixed drives.
        if (not re.fullmatch(r"[A-Za-z]:", path.drive)
                or any(":" in part for part in path.parts[1:])
                or windll.kernel32.GetDriveTypeW(path.anchor) != 3):
            raise HashError("file_not_authorized")
    for component in (*reversed(path.parents), path):
        details = component.lstat()
        if stat.S_ISLNK(details.st_mode) or (
            getattr(details, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise HashError("file_not_authorized")
    return path


def fingerprint(details):
    return (details.st_dev, details.st_ino, details.st_size, details.st_mtime_ns,
            details.st_ctime_ns)


@dataclass
class FileGrant:
    stream: object
    baseline: tuple

    def calculate(self):
        start = time.monotonic()
        stream = self.stream
        size = 0
        digest = hashlib.sha256()
        if fingerprint(os.fstat(stream.fileno())) != self.baseline:
            raise HashError("file_changed")
        stream.seek(0)
        while True:
            if time.monotonic() - start >= HASH_SECONDS:
                raise HashError("timeout")
            block = stream.read(CHUNK_BYTES)
            if not block:
                break
            size += len(block)
            if size > MAX_FILE_BYTES:
                raise HashError("file_too_large")
            digest.update(block)
        if fingerprint(os.fstat(stream.fileno())) != self.baseline or size != self.baseline[2]:
            raise HashError("file_changed")
        return {"sha256": digest.hexdigest(), "bytes": size, "evidence_source": "local_file_bytes"}


def open_grants(entries, stack):
    """Open read-only, process-lifetime handles. The extension supplies grant IDs only."""
    if not isinstance(entries, dict) or len(entries) > MAX_GRANTS:
        raise HashError("invalid_file_grants")
    grants = {}
    for key, filename in entries.items():
        if (not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)
                or not isinstance(filename, str) or len(filename) > 1024):
            raise HashError("invalid_file_grants")
        path = local_path(Path(filename))
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise HashError("file_not_authorized")
        if before.st_size > MAX_FILE_BYTES:
            raise HashError("file_too_large")
        stream = stack.enter_context(path.open("rb"))
        after = os.fstat(stream.fileno())
        # Windows can expose different ctime values through path and handle APIs.
        # Compare file identity, size and last-write time across the open.
        if not stat.S_ISREG(after.st_mode) or fingerprint(before)[:4] != fingerprint(after)[:4]:
            raise HashError("file_changed")
        grants[key] = FileGrant(stream, fingerprint(after))
    return grants
