"""Windows native host manifest generation and read-only installation dry run."""

import argparse
import base64
import ctypes
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import sys

from src.srdc.file_hashing import HashError, fingerprint, local_path
from src.srdc.native_messaging import EXTENSION_ID, database_path, load_host_config
from src.srdc.report import unique_fields
from .registry import HOST_NAME, KEY, SLOTS, TARGET, Registration, read_windows_registry, review_registry

LAUNCHER = "SRDC.NativeHost.exe"
PYTHON = "runtime/python.exe"
REQUIRED = {LAUNCHER, PYTHON, "bootstrap.py", "host.json", "src/srdc/native_messaging.py"}
SHA256 = re.compile(r"[a-f0-9]{64}")
DOS_DEVICE = re.compile(r"(?:CON(?:IN\$|OUT\$)?|PRN|AUX|NUL|(?:COM|LPT)[0-9¹²³])(?:\..*)?\Z", re.I)
MAX_FILE = 512 * 1024**2
MAX_PACKAGE = 1024**3
MAX_ENTRIES = 2048
MAX_INVENTORY = 256 * 1024


def windows_path(value):
    path = PureWindowsPath(value)
    if (
        not path.is_absolute() or not re.fullmatch(r"[A-Za-z]:", path.drive)
        or len(str(path)) > 240
        or any(part.endswith((" ", ".")) or DOS_DEVICE.fullmatch(part)
               or any(ord(char) < 32 or char in '<>:"|?*' for char in part)
               for part in path.parts[1:])
    ):
        raise ValueError("unsafe_windows_path")
    return path


def safe_local_path(value, *, directory=False, allow_missing=False):
    path = Path(windows_path(value))
    local_path(path.parent)
    try:
        details = local_path(path).lstat()
    except FileNotFoundError:
        if allow_missing and not directory:
            return path
        raise
    if not (stat.S_ISDIR(details.st_mode) if directory else stat.S_ISREG(details.st_mode)):
        raise ValueError("unexpected_file_type")
    return path


def native_manifest(extension_id, launcher):
    if not isinstance(extension_id, str) or not EXTENSION_ID.fullmatch(extension_id):
        raise ValueError("invalid_extension_id")
    path = windows_path(launcher)
    if path.name != LAUNCHER:
        raise ValueError("invalid_launcher_name")
    return {"name": HOST_NAME, "description": "SRDC local companion",
            "path": str(path), "type": "stdio",
            "allowed_origins": [f"chrome-extension://{extension_id}/"]}


def inventory_bytes(path, limit):
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise ValueError("inventory_too_large")
    return data


def artifact_digest(path, inspection):
    total = 0
    digest = hashlib.sha256()
    with path.open("rb") as file:
        opened = os.fstat(file.fileno())
        if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                or fingerprint(opened)[:4] != fingerprint(inspection)[:4]):
            raise ValueError("artifact_changed_during_verification")
        for block in iter(lambda: file.read(1024 * 1024), b""):
            total += len(block)
            if total > MAX_FILE:
                raise ValueError("artifact_too_large")
            digest.update(block)
        if fingerprint(os.fstat(file.fileno())) != fingerprint(opened):
            raise ValueError("artifact_changed_during_verification")
    return total, digest.hexdigest()


def verify_package(root, inventory, expected_inventory):
    if not isinstance(expected_inventory, str) or not SHA256.fullmatch(expected_inventory):
        raise ValueError("independent_inventory_pin_required")
    if inventory.is_relative_to(root):
        raise ValueError("inventory_must_be_detached")
    raw = inventory_bytes(inventory, MAX_INVENTORY)
    if hashlib.sha256(raw).hexdigest() != expected_inventory:
        raise ValueError("inventory_digest_mismatch")
    data = json.loads(raw, object_pairs_hook=unique_fields)
    if (not isinstance(data, dict) or data.keys() != {"version", "files"}
            or type(data["version"]) is not int or data["version"] != 1
            or not isinstance(data["files"], dict) or len(data["files"]) > MAX_ENTRIES):
        raise ValueError("invalid_package_inventory")
    expected = data["files"]
    if not REQUIRED <= expected.keys():
        raise ValueError("required_artifact_missing")
    keys = set()
    for name, sha in expected.items():
        parts = name.split("/")
        if (any(part in ("", ".", "..") for part in parts) or "\\" in name
                or not isinstance(sha, str) or not SHA256.fullmatch(sha)):
            raise ValueError("invalid_package_inventory")
        windows_path(root.joinpath(*parts))
        folded = name.casefold()
        if folded in keys:
            raise ValueError("duplicate_artifact_path")
        keys.add(folded)

    remaining = set(expected)
    pending = [root]
    visited = total = 0
    while pending:
        with os.scandir(pending.pop()) as items:
            for item in items:
                visited += 1
                if visited > MAX_ENTRIES:
                    raise ValueError("too_many_package_entries")
                path = Path(item.path)
                windows_path(path)
                details = item.stat(follow_symlinks=False)
                if stat.S_ISLNK(details.st_mode) or details.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ValueError("artifact_reparse_point")
                if stat.S_ISDIR(details.st_mode):
                    pending.append(path)
                    continue
                name = path.relative_to(root).as_posix()
                # Windows DirEntry.stat can report zero for link count and file identity.
                details = path.lstat()
                if details.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ValueError("artifact_reparse_point")
                if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1 or name not in remaining:
                    raise ValueError("unexpected_package_artifact")
                if details.st_size > MAX_FILE or total + details.st_size > MAX_PACKAGE:
                    raise ValueError("package_size_exceeded")
                size, digest = artifact_digest(path, details)
                if size != details.st_size or digest != expected[name]:
                    raise ValueError("artifact_digest_mismatch")
                total += size
                remaining.remove(name)
    if remaining:
        raise ValueError("package_artifact_missing")
    return {"files_verified": len(expected), "bytes_verified": total}


def authenticode_status(path):
    """Use Windows trust policy without running the candidate executable."""
    buffer = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < length < len(buffer):
        raise ValueError("windows_signature_verifier_unavailable")
    shell = Path(buffer.value) / "WindowsPowerShell/v1.0/powershell.exe"
    command = (
        '$ErrorActionPreference="Stop"; '
        'Import-Module "$PSHOME\\Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1"; '
        '$p = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::In.ReadToEnd())); '
        '$s = Get-AuthenticodeSignature -LiteralPath $p; '
        'if ($s.Status -eq "Valid" -and $s.SignerCertificate) { '
        '[Convert]::ToBase64String($s.SignerCertificate.RawData) }'
    )
    encoded = base64.b64encode(command.encode("utf-16-le")).decode("ascii")
    try:
        result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                                input=base64.b64encode(str(path).encode("utf-8")).decode("ascii"),
                                capture_output=True, text=True,
                                timeout=15, check=True)
        certificate = base64.b64decode(result.stdout.strip(), validate=True)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError("windows_signature_verifier_failed") from exc
    return hashlib.sha256(certificate).hexdigest() if certificate else None


def verify_signer(path, expected, signature=authenticode_status):
    if not isinstance(expected, str) or not SHA256.fullmatch(expected):
        raise ValueError("independent_publisher_pin_required")
    if signature(path) != expected:
        raise ValueError("authenticode_signer_unverified")


def proposed_install(args):
    package = safe_local_path(args.package, directory=True)
    target = safe_local_path(args.manifest, allow_missing=True)
    if target.suffix.lower() != ".json" or target.is_relative_to(package):
        raise ValueError("manifest_must_be_json_outside_package")
    launcher = safe_local_path(package / LAUNCHER, allow_missing=True)
    manifest = native_manifest(args.extension_id, launcher)
    output = {
        "dry_run": True, "writes_performed": False, "status": "blocked",
        "manifest_path": str(target), "proposed_manifest": manifest,
        "operator_config_path": str(package / "host.json"),
        "proposed_registry": {"slot": TARGET, "key": KEY, "value_type": "REG_SZ", "value": str(target)},
        "blockers": [],
    }
    blockers = output["blockers"]
    try:
        snapshot = read_windows_registry()
        output["registry"] = {slot: "occupied" if slot in snapshot else "absent" for slot in SLOTS}
        review_registry(snapshot, Registration(str(target), True))
    except OSError:
        blockers.append("registry_read_failed")
    except ValueError as exc:
        blockers.append(str(exc))
    # Phase 6A plans only new installations. Existing files or registrations
    # require a separately reviewed ownership receipt and approval in Phase 6B.
    if target.exists():
        blockers.append("manifest_target_occupied")
    if not launcher.is_file():
        blockers.append("launcher_missing")
    if not all((args.inventory, args.inventory_sha256, args.launcher_signer, args.python_signer)):
        blockers.append("independent_inventory_and_signer_pins_required")
    elif not blockers:
        try:
            inventory = safe_local_path(args.inventory)
            output["integrity"] = verify_package(package, inventory, args.inventory_sha256)
            verify_signer(launcher, args.launcher_signer)
            verify_signer(package / PYTHON, args.python_signer)
            config = load_host_config(package / "host.json")
            if config["extension_ids"] != [args.extension_id] or config["file_grants"] != {} or "virustotal" in config:
                raise ValueError("operator_config_not_exact_and_offline")
            database = database_path(str(windows_path(config["database"])))
            if database.is_relative_to(package) or database == target:
                raise ValueError("database_must_be_separate")
            output["operator_config"] = "exact_origin_offline_no_file_grants"
        except (OSError, HashError, ValueError, RecursionError) as exc:
            blockers.append(str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]+", str(exc))
                            else "artifact_or_config_preflight_failed")
    if not blockers:
        output["status"] = "reviewable_requires_phase_6b_approval"
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extension-id", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--print-manifest", type=Path, metavar="LAUNCHER")
    group.add_argument("--dry-run", action="store_true")
    parser.add_argument("--package", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--inventory-sha256")
    parser.add_argument("--launcher-signer", help="Expected SHA-256 of the launcher signer certificate DER")
    parser.add_argument("--python-signer", help="Expected SHA-256 of the Python signer certificate DER")
    args = parser.parse_args(argv)
    if os.name != "nt":
        parser.error("Windows preflight requires Windows")
    if not EXTENSION_ID.fullmatch(args.extension_id):
        parser.error("extension ID must be 32 characters from a through p")
    if args.dry_run and (args.package is None or args.manifest is None):
        parser.error("--dry-run requires --package and --manifest")
    try:
        if args.print_manifest:
            launcher = safe_local_path(args.print_manifest, allow_missing=True)
            result = native_manifest(args.extension_id, launcher)
        else:
            result = proposed_install(args)
    except (OSError, HashError, ValueError):
        print(json.dumps({"writes_performed": False, "status": "preflight_path_rejected"}))
        return 1
    print(json.dumps(result, indent=2))
    return int(result.get("status") == "blocked")


if __name__ == "__main__":
    sys.exit(main())
