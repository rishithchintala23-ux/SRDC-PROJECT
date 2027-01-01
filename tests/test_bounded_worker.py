import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts.bounded_checkpoint_worker import MIB, run_bounded
from scripts.validate_checkpoints import HEADS, head_shapes, inspect_checkpoint


class InputBudgetTests(unittest.TestCase):
    def test_oversized_checkpoint_rejected_before_hashing_or_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "oversized.pt"
            path.write_bytes(b"1234")
            with patch("scripts.validate_checkpoints.MAX_FILE_BYTES", 3):
                with self.assertRaisesRegex(ValueError, "supported file size"):
                    inspect_checkpoint(path, "0" * 64, 0)


@unittest.skipUnless(os.name == "nt", "Windows Job Objects")
class BoundedWorkerTests(unittest.TestCase):
    def test_kernel_limits_and_cleanup(self):
        self.assertEqual(run_bounded("import time; time.sleep(30)", [],
                                     memory_bytes=64*MIB, seconds=1)["error"], "timeout")
        probe = """
import ctypes
allocate = ctypes.windll.kernel32.VirtualAlloc
allocate.restype = ctypes.c_void_p
assert not allocate(None, 256 * 1024**2, 0x3000, 4)
print('{"denied": true}')
"""
        self.assertEqual(run_bounded(probe, [], memory_bytes=64*MIB, seconds=10),
                         {"result": {"denied": True}})
        self.assertEqual(run_bounded("print('x' * (3 * 1024**2))", [],
                                     memory_bytes=64*MIB, seconds=10)["error"], "output_limit")

    def test_synthetic_checkpoint_and_contract_rejection(self):
        import torch

        worker = Path(__file__).resolve().parents[1] / "scripts/bounded_checkpoint_worker.py"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.pt"
            state = {name: torch.zeros(shape) for name, shape in
                     head_shapes(HEADS["development-binary"]).items()}

            def run(smoke=0):
                with path.open("rb") as artifact:
                    digest = hashlib.file_digest(artifact, "sha256").hexdigest()
                process = subprocess.run(
                    [sys.executable, "-B", str(worker), str(path), "--sha256", digest,
                     "--isolated", "--approve-load", "--expected-head", "development-binary",
                     "--head-smoke", str(smoke)], capture_output=True, timeout=125,
                )
                return json.loads(process.stdout)

            torch.save(state, path)
            self.assertEqual(run(2)["result"]["smoke"]["warm_runs"], 2)
            variants = [{k: v for k, v in state.items() if k != "network.0.bias"},
                        {**state, "unexpected": torch.zeros(1)},
                        {**state, "network.0.bias": torch.zeros(1)},
                        {**state, "network.0.bias": torch.zeros(1024, dtype=torch.complex64)}]
            for variant in variants:
                torch.save(variant, path)
                self.assertEqual(run()["error"], "validation_rejected")
            path.write_bytes(b"invalid")
            self.assertEqual(run()["error"], "validation_rejected")
