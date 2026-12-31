"""Only local, harmless fixtures. Windows registry writes are never imported."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO, StringIO
from unittest.mock import Mock, patch

from src.srdc import native_messaging as native
from tools.native_host import prepare, registry

EXTENSION_ID = "abcdefghijklmnopabcdefghijklmnop"
SOURCE = Path(__file__).resolve().parents[1]
ORIGIN = f"chrome-extension://{EXTENSION_ID}/"


class ManifestTests(unittest.TestCase):
    def test_exact_identity_and_fixed_launcher(self):
        manifest = prepare.native_manifest(EXTENSION_ID, r"D:\SRDC\SRDC.NativeHost.exe")
        self.assertEqual(manifest["name"], "com.srdc.companion")
        self.assertEqual(manifest["allowed_origins"], [ORIGIN])
        self.assertEqual(manifest["type"], "stdio")
        for bad in ("", EXTENSION_ID.upper(), EXTENSION_ID[:-1] + "q", ORIGIN, EXTENSION_ID + "\n"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "invalid_extension_id"):
                prepare.native_manifest(bad, r"D:\SRDC\SRDC.NativeHost.exe")

    def test_unsafe_path_forms_and_renamed_executable_are_rejected(self):
        paths = [r"relative\SRDC.NativeHost.exe", r"D:relative\SRDC.NativeHost.exe",
                 r"\\server\share\SRDC.NativeHost.exe", r"\\?\C:\SRDC.NativeHost.exe",
                 r"D:\SRDC\..\SRDC.NativeHost.exe", r"D:\SRDC\NUL.txt\SRDC.NativeHost.exe",
                 r"D:\SRDC \SRDC.NativeHost.exe", r"D:\SRDC\SRDC.NativeHost.exe:evil",
                 r"D:\SRDC\python.exe"]
        for path in paths:
            with self.subTest(path=path), self.assertRaises(ValueError):
                prepare.native_manifest(EXTENSION_ID, path)

    @unittest.skipUnless(sys.platform == "win32", "Windows paths")
    def test_dry_run_prints_intended_changes_without_writing(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "package"
            root.mkdir()
            target = base / "native-manifest.json"
            with patch.object(prepare, "read_windows_registry", return_value={}), patch("sys.stdout", StringIO()) as output:
                result = prepare.main(["--extension-id", EXTENSION_ID, "--dry-run",
                                       "--package", str(root), "--manifest", str(target)])
                plan = json.loads(output.getvalue())
            self.assertEqual(result, 1)
            self.assertFalse(plan["writes_performed"])
            self.assertIn("launcher_missing", plan["blockers"])
            self.assertEqual(plan["proposed_manifest"]["allowed_origins"], [ORIGIN])
            self.assertEqual(plan["proposed_registry"]["slot"], registry.TARGET)
            self.assertEqual(list(root.iterdir()), [])
            self.assertFalse(target.exists())

    @unittest.skipUnless(sys.platform == "win32", "Windows package verification")
    def test_package_pin_artifact_hash_and_unexpected_contents(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "package"
            expected = {}
            for name in prepare.REQUIRED:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"harmless bytes, never executed")
                expected[name] = hashlib.sha256(path.read_bytes()).hexdigest()
            inventory = base / "inventory.json"
            raw = json.dumps({"version": 1, "files": expected}).encode()
            inventory.write_bytes(raw)
            pin = hashlib.sha256(raw).hexdigest()
            self.assertEqual(prepare.verify_package(root, inventory, pin)["files_verified"], len(expected))
            with self.assertRaisesRegex(ValueError, "inventory_digest_mismatch"):
                prepare.verify_package(root, inventory, "0"*64)
            extra = root / "extra.dll"
            extra.write_bytes(b"extra")
            with self.assertRaisesRegex(ValueError, "unexpected_package_artifact"):
                prepare.verify_package(root, inventory, pin)
            extra.unlink()
            (root / "bootstrap.py").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "artifact_digest_mismatch"):
                prepare.verify_package(root, inventory, pin)

    @unittest.skipUnless(sys.platform == "win32", "Windows package verification")
    def test_package_rejects_reparse_attributes(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "package"
            root.mkdir()
            inventory = base / "inventory.json"
            raw = json.dumps({"version": 1, "files": dict.fromkeys(prepare.REQUIRED, "0"*64)}).encode()
            inventory.write_bytes(raw)
            entry = Mock(path=str(root / prepare.LAUNCHER))
            entry.stat.return_value = Mock(st_mode=0o100600, st_file_attributes=0x400)
            fake_directory = Mock()
            fake_directory.__enter__ = Mock(return_value=iter([entry]))
            fake_directory.__exit__ = Mock(return_value=False)
            with patch.object(prepare.os, "scandir", return_value=fake_directory):
                with self.assertRaisesRegex(ValueError, "artifact_reparse_point"):
                    prepare.verify_package(root, inventory, hashlib.sha256(raw).hexdigest())

    def test_signer_requires_exact_independent_pin(self):
        path = Path("synthetic.exe")
        prepare.verify_signer(path, "a"*64, signature=lambda _: "a"*64)
        for signer in (None, "b"*64):
            with self.assertRaisesRegex(ValueError, "authenticode_signer_unverified"):
                prepare.verify_signer(path, "a"*64, signature=lambda _: signer)

    @unittest.skipUnless(sys.platform == "win32", "Windows dry-run fixture")
    def test_verified_fixture_produces_reviewable_plan_without_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            root = base / "package"
            files = {}
            for name in prepare.REQUIRED:
                artifact = root / name
                artifact.parent.mkdir(parents=True, exist_ok=True)
                if name == "host.json":
                    artifact.write_text(json.dumps({"extension_ids": [EXTENSION_ID],
                                                    "database": str(base / "history.sqlite3"),
                                                    "file_grants": {}}), encoding="utf-8")
                else:
                    artifact.write_bytes(b"simulated signed bytes")
                files[name] = hashlib.sha256(artifact.read_bytes()).hexdigest()
            inventory = base / "inventory.json"
            raw = json.dumps({"version": 1, "files": files}).encode()
            inventory.write_bytes(raw)
            signer = "a" * 64
            target = base / "host-manifest.json"
            with patch.object(prepare, "read_windows_registry", return_value={}), \
                    patch.object(prepare, "verify_signer") as signature, patch("sys.stdout", StringIO()) as stdout:
                result = prepare.main(["--dry-run", "--extension-id", EXTENSION_ID, "--package", str(root),
                                       "--manifest", str(target), "--inventory", str(inventory),
                                       "--inventory-sha256", hashlib.sha256(raw).hexdigest(),
                                       "--launcher-signer", signer, "--python-signer", signer])
                plan = json.loads(stdout.getvalue())
            self.assertEqual(result, 0)
            self.assertEqual(plan["status"], "reviewable_requires_phase_6b_approval")
            self.assertEqual(signature.call_count, 2)
            self.assertFalse(target.exists())
            self.assertFalse((base / "history.sqlite3").exists())


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.new = registry.Registration(r"D:\SRDC\v2\manifest.json", True)
        self.old = registry.Registration(r"D:\SRDC\v1\manifest.json", True)

    def test_conflicts_never_apply(self):
        for slot in ("HKCU:32", "HKLM:32", "HKLM:64"):
            fixture = registry.SimulatedRegistry({slot: self.old})
            with self.assertRaisesRegex(ValueError, "registry_view_conflict"):
                registry.simulate_registration(fixture, self.new, lambda: True)
            self.assertEqual(fixture.entries, {slot: self.old})
        fixture = registry.SimulatedRegistry({registry.TARGET: self.old})
        with self.assertRaisesRegex(ValueError, "registry_owner_unverified"):
            registry.simulate_registration(fixture, self.new, lambda: True)

    def test_identical_hkcu_views_do_not_prove_two_keys_or_ownership(self):
        fixture = registry.SimulatedRegistry({"HKCU:32": self.old, "HKCU:64": self.old})
        with self.assertRaisesRegex(ValueError, "registry_user_views_may_alias"):
            registry.simulate_registration(fixture, self.new, lambda: True)
        self.assertEqual(fixture.entries, {"HKCU:32": self.old, "HKCU:64": self.old})

    def test_simulated_registration_rollback_upgrade_and_uninstall(self):
        fixture = registry.SimulatedRegistry()
        initial = registry.simulate_registration(fixture, self.old, lambda: True)
        with self.assertRaisesRegex(ValueError, "health_check_failed"):
            registry.simulate_registration(fixture, self.new, lambda: False, initial)
        self.assertEqual(fixture.entries[registry.TARGET], self.old)
        upgrade = registry.simulate_registration(fixture, self.new, lambda: True, initial)
        registry.simulate_rollback(fixture, upgrade)
        self.assertEqual(fixture.entries[registry.TARGET], self.old)
        registry.simulate_uninstall(fixture, initial)
        self.assertFalse(fixture.entries)

    def test_external_changes_stop_cleanup(self):
        fixture = registry.SimulatedRegistry()
        receipt = registry.simulate_registration(fixture, self.new, lambda: True)
        fixture.entries["HKLM:64"] = self.old
        with self.assertRaisesRegex(ValueError, "registry_changed"):
            registry.simulate_uninstall(fixture, receipt)
        self.assertEqual(fixture.entries[registry.TARGET], self.new)

    def test_change_during_health_check_stops_without_clobbering_the_new_owner(self):
        fixture = registry.SimulatedRegistry()

        def health():
            fixture.entries[registry.TARGET] = self.old
            return True

        with self.assertRaisesRegex(ValueError, "registry_changed"):
            registry.simulate_registration(fixture, self.new, health)
        self.assertEqual(fixture.entries[registry.TARGET], self.old)

    @unittest.skipUnless(sys.platform == "win32", "Windows registry API fixture")
    def test_windows_discovery_uses_only_query_and_view_access(self):
        import winreg

        handle = Mock()
        handle.__enter__ = Mock(return_value=handle)
        handle.__exit__ = Mock(return_value=False)
        missing = FileNotFoundError()
        with patch.object(winreg, "OpenKey", side_effect=[missing, handle, missing, missing]) as opened, \
                patch.object(winreg, "QueryInfoKey", return_value=(0, 1, 0)), \
                patch.object(winreg, "QueryValueEx", return_value=(self.old.path, winreg.REG_SZ)):
            self.assertEqual(registry.read_windows_registry(), {registry.TARGET: self.old})
        expected = winreg.KEY_QUERY_VALUE | winreg.KEY_ENUMERATE_SUB_KEYS
        self.assertEqual([call.args[3] for call in opened.call_args_list],
                         [expected | flag for flag in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY,
                                                        winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY)])


class PackagedBootstrapTests(unittest.TestCase):
    def test_isolated_python_health_privacy_and_transport_errors(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copytree(SOURCE / "src", root / "src", ignore=shutil.ignore_patterns("__pycache__"))
            bootstrap = root / "bootstrap.py"
            shutil.copyfile(SOURCE / "tools/native_host/launcher/bootstrap.py", bootstrap)
            config = root / "host.json"
            database = root / "history.sqlite3"
            config.write_text(json.dumps({"extension_ids": [EXTENSION_ID], "database": str(database),
                                          "file_grants": {}}), encoding="utf-8")
            argv = [sys.executable, "-ISB", str(bootstrap), "--config", str(config)]
            denied = subprocess.run([*argv, "chrome-extension://" + "p"*32 + "/"],
                                    input=b"", capture_output=True, timeout=15)
            self.assertEqual(denied.returncode, 1)
            self.assertEqual(denied.stdout, b"")
            self.assertFalse(database.exists())

            def frame(number, op, params=None):
                payload = json.dumps({"version": 1, "id": str(number), "op": op,
                                      "params": params or {}}).encode()
                return native.HEADER.pack(len(payload)) + payload

            data = b"".join((frame(1, "health"), frame(2, "privacy.intelligence.get"),
                             frame(3, "model.availability"), frame(4, "privacy.get"),
                             frame(5, "privacy.set", {"history_enabled": True, "retention_days": 3}),
                             frame(6, "history.list", {"limit": 10}),
                             native.HEADER.pack(1) + b"{",
                             native.HEADER.pack(native.MAX_REQUEST_BYTES + 1)))
            allowed = subprocess.run([*argv, ORIGIN, "--parent-window=0"],
                                     input=data, capture_output=True, timeout=15)
            self.assertEqual(allowed.returncode, 1)
            stream = BytesIO(allowed.stdout)
            decoded = [json.loads(native.read_frame(stream)) for _ in range(8)]
            self.assertEqual(decoded[0]["result"]["status"], "ready")
            self.assertFalse(decoded[1]["result"]["online_enabled"])
            self.assertFalse(decoded[1]["result"]["provider_configured"])
            self.assertEqual(decoded[2]["result"]["real"], "unavailable_unvalidated")
            self.assertFalse(decoded[3]["result"]["history_enabled"])
            self.assertEqual(decoded[4]["result"]["retention_days"], 3)
            self.assertEqual(decoded[5]["result"]["scans"], [])
            self.assertEqual(decoded[6]["error"]["code"], "invalid_json")
            self.assertEqual(decoded[7]["error"]["code"], "invalid_frame_size")
            self.assertIsNone(native.read_frame(stream))
