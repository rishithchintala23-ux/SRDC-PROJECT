import hashlib
from importlib.util import find_spec
from io import BytesIO, StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from scripts import validate_checkpoints as validator


def archive_with(*members):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        for name, data in members:
            archive.writestr(name, data)
    return stream


def safe_header(header, payload):
    metadata = json.dumps(header).encode()
    return BytesIO(len(metadata).to_bytes(8, "little") + metadata + payload)


class CheckpointLimitsTests(unittest.TestCase):
    def test_rejects_invalid_pin_before_dispatch(self):
        with patch.object(validator, "inspect_checkpoint") as inspect, patch("sys.stderr", StringIO()):
            with self.assertRaises(SystemExit):
                validator.main(["--inspect", "synthetic.pt", "--isolated",
                                "--approve-load", "--sha256", "invalid"])
            inspect.assert_not_called()

    def test_zip_rejects_unknown_members_and_invalid_trailer(self):
        stream = archive_with(("fixture/data.pkl", b""), ("fixture/constants.pkl", b""))
        with self.assertRaisesRegex(ValueError, "unsupported PyTorch ZIP member"):
            validator.zip_preflight(stream)
        stream = archive_with(("fixture/data.pkl", b""))
        with self.assertRaises(ValueError):
            validator.zip_preflight(BytesIO(stream.getvalue()[:-1]))

    def test_zip_bounds_expanded_payload_metadata_and_storage_count(self):
        stream = archive_with(("fixture/data.pkl", b"safe test bytes"),
                              ("fixture/data/0", b"a" * 2048),
                              ("fixture/data/1", b"b" * 2048))
        for budget, limit, message in (
            ("MAX_EXPANDED_BYTES", 64, "expanded ZIP"),
            ("MAX_METADATA_BYTES", 64, "metadata budget"),
            ("MAX_TENSORS", 1, "storage count"),
        ):
            with self.subTest(budget=budget), patch.object(validator, budget, limit):
                with self.assertRaisesRegex(ValueError, message):
                    validator.zip_preflight(stream)

    def test_safetensors_preflight_checks_dtype_shape_and_offsets(self):
        for dtype, shape, span, message in (
            ("U8", [1], [0, 4], "dtype"),
            ("F32", [True], [0, 4], "shape"),
            ("F32", [1], [0, 3], "offsets"),
            ("F32", [1], [1, 5], "offsets"),
        ):
            with self.subTest(message=message):
                stream = safe_header({"weight": {"dtype": dtype, "shape": shape,
                                                 "data_offsets": span}}, b"\x00" * 4)
                with self.assertRaisesRegex(ValueError, message):
                    validator.safetensors_preflight(stream)

    def test_safetensors_rejects_overlapping_offsets(self):
        descriptor = {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}
        stream = safe_header({"first": descriptor, "second": descriptor}, b"\x00" * 4)
        with self.assertRaisesRegex(ValueError, "overlaps"):
            validator.safetensors_preflight(stream)

    @unittest.skipUnless(find_spec("torch") and find_spec("safetensors"),
                         "validation runtime is required for serialized fixtures")
    def test_inspects_locally_generated_tensor_files(self):
        import torch
        from safetensors.torch import save_file

        self.addCleanup(torch.serialization.add_safe_globals, torch.serialization.get_safe_globals())
        previous_threads = torch.get_num_threads()
        self.addCleanup(torch.set_num_threads, previous_threads)
        state = {"linear.weight": torch.ones((2, 3), dtype=torch.float32)}
        with tempfile.TemporaryDirectory() as temporary:
            for extension, save in ((".pt", torch.save), (".safetensors", save_file)):
                with self.subTest(extension=extension):
                    path = Path(temporary, "synthetic" + extension)
                    save(state, str(path))
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    record = validator.inspect_checkpoint(path, digest, 0, 1)
                    self.assertEqual(record["tensors"]["linear.weight"],
                                     {"shape": [2, 3], "dtype": "torch.float32"})
                    self.assertEqual(record["logical_tensor_bytes"], 24)
                    self.assertEqual(record["architecture_candidates"], [])

    @unittest.skipUnless(find_spec("torch"), "PyTorch is required for tensor fixtures")
    def test_rejects_unsupported_tensor_dtype_rank_and_count(self):
        import torch

        with self.assertRaisesRegex(ValueError, "dtype"):
            validator.tensor_metadata(torch, {"weight": torch.zeros(1, dtype=torch.uint8)})
        with self.assertRaisesRegex(ValueError, "shape"):
            validator.tensor_metadata(torch, {"weight": torch.zeros((1,) * 9)})
        with patch.object(validator, "MAX_TENSORS", 1):
            with self.assertRaisesRegex(ValueError, "count"):
                validator.tensor_metadata(torch, {"first": torch.zeros(1), "second": torch.zeros(1)})
