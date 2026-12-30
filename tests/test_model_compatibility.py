import hashlib
from importlib.util import find_spec
from io import BytesIO, StringIO
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import validate_checkpoints as validator


class ModelCompatibilityTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("torch") and find_spec("transformers"),
                         "validation environment is required for the GPT-2 smoke test")
    def test_random_gpt2_cpu_forward(self):
        import torch
        from transformers import GPT2Config, GPT2Model

        config = GPT2Config(vocab_size=64, n_positions=16, n_embd=16, n_layer=1, n_head=2,
                            bos_token_id=1, eos_token_id=2, pad_token_id=2, use_cache=False)
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(42)
            model = GPT2Model(config).eval()
        ids = torch.tensor([[1, 5 + slot, 2, 2] for slot in range(7)])
        mask = torch.tensor([[1, 1, 1, 0]] * 7)
        with torch.inference_mode():
            hidden = model(input_ids=ids, attention_mask=mask).last_hidden_state
        self.assertEqual(tuple(hidden.shape), (7, 4, 16))
        self.assertEqual(hidden.device.type, "cpu")
        self.assertTrue(torch.isfinite(hidden).all().item())

    def test_inventory_hashes_raw_bytes(self):
        data = b"test fixture; no serialized objects"
        with BytesIO(data) as stream:
            record = validator.inventory_file(Path("fixture.pt"), stream)
            self.assertEqual(stream.tell(), 0)
        self.assertEqual(record, {"file": "fixture.pt", "bytes": len(data),
                                  "sha256": hashlib.sha256(data).hexdigest()})

    def test_development_heads_require_exact_keys_and_shapes(self):
        for name, widths in validator.HEADS.items():
            with self.subTest(name=name):
                shapes = validator.head_shapes(widths)
                self.assertEqual(validator.architecture_candidates(shapes), [name])
                shapes["network.0.weight"] = (widths[1], 11 * 768)
                self.assertEqual(validator.architecture_candidates(shapes), [])

    def test_deep_family_head_matches_source_final_layer_index(self):
        shapes = validator.head_shapes(validator.HEADS["development-family"])
        self.assertEqual(shapes["network.15.weight"], (12, 256))
        self.assertNotIn("network.16.weight", shapes)

    def test_inspection_requires_explicit_approval(self):
        with patch.object(validator, "inspect_checkpoint") as inspect:
            with patch("sys.stderr", new_callable=StringIO):
                with self.assertRaises(SystemExit) as result:
                    validator.main(["--inspect", "fixture.pth", "--isolated",
                                    "--sha256", "0" * 64])
            self.assertEqual(result.exception.code, 2)
            inspect.assert_not_called()

    def test_pooling_shape_alone_does_not_establish_axis(self):
        shapes = {
            "gpt2model.wte.weight": (50257, 768),
            "gpt2model.wpe.weight": (1024, 768),
            "fc1.weight": (2, 344064),
            "fc1.bias": (2,),
        }
        self.assertEqual(validator.architecture_candidates(shapes),
                         ["reference-time-max-pool", "official-hidden-max-or-average-pool"])

    def test_lstm_signature_requires_recurrent_weights(self):
        shapes = {
            "gpt2model.wte.weight": (50257, 768),
            "gpt2model.wpe.weight": (1024, 768),
            "fc1.weight": (2, 896),
            "fc1.bias": (2,),
            "lstm.weight_ih_l0": (512, 768),
            "lstm.weight_hh_l0": (512, 128),
            "lstm.bias_ih_l0": (512,),
            "lstm.bias_hh_l0": (512,),
        }
        self.assertEqual(validator.architecture_candidates(shapes), ["official-lstm"])
        del shapes["lstm.bias_ih_l0"]
        self.assertEqual(validator.architecture_candidates(shapes), [])

    def test_reports_follow_explicit_order_and_preserve_observed_inactivity(self):
        report = dict(zip(validator.OFFICIAL_ORDER, (
            "queried system information", "dropped text file", "read registry", "opened file",
            "read text extension", "enumerated directory", "",
        )))
        self.assertEqual(validator.ordered_report(report, validator.OFFICIAL_ORDER),
                         tuple(report.values()))
        ordered = validator.ordered_report(report, validator.DEVELOPMENT_ORDER)
        self.assertEqual(ordered, tuple(report[key] for key in
                         ("api", "files", "extensions", "registry", "directories", "drop", "strings")))
        self.assertEqual(ordered[-1], "")
        report["strings"] = None
        with self.assertRaisesRegex(ValueError, "insufficient behavioral evidence"):
            validator.ordered_report(report, validator.DEVELOPMENT_ORDER)
        del report["strings"]
        with self.assertRaisesRegex(ValueError, "insufficient behavioral evidence"):
            validator.ordered_report(report, validator.OFFICIAL_ORDER)

    def test_hash_mismatch_stops_before_load(self):
        with tempfile.TemporaryDirectory() as folder:
            checkpoint = Path(folder, "fixture.pt")
            checkpoint.write_bytes(b"fixture")
            with patch.object(validator, "restricted_load") as loader:
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    validator.inspect_checkpoint(checkpoint, "0" * 64, 0, 1)
                loader.assert_not_called()

    def test_rejects_unpatched_or_legacy_checkpoints(self):
        stream = BytesIO(b"not a torch ZIP archive")
        for version, message in (("2.5.1", "patched"), ("2.6.0", "non-ZIP")):
            with self.subTest(version=version):
                with self.assertRaisesRegex(ValueError, message):
                    validator.restricted_load(SimpleNamespace(__version__=version),
                                              Path("fixture.pt"), stream)

    def test_pytorch_is_called_only_with_restricted_cpu_loading(self):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("fixture/data.pkl", b"mock loader only")
        torch = SimpleNamespace(__version__="2.6.0+cpu",
                                serialization=SimpleNamespace(get_safe_globals=lambda: []))
        with patch.object(torch, "load", create=True) as loader:
            validator.restricted_load(torch, Path("fixture.pt"), stream)
            loader.assert_called_once_with(stream, map_location="cpu", weights_only=True)
        torch.serialization.get_safe_globals = lambda: [object]
        with self.assertRaisesRegex(ValueError, "empty user allowlist"):
            validator.restricted_load(torch, Path("fixture.pt"), stream)


if __name__ == "__main__":
    unittest.main()
