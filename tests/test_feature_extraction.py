from contextlib import closing
import json
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import extract_gpt2_features as extraction
from scripts.prepare_dataset import STREAMS, digest


class FeatureExtractionTests(unittest.TestCase):
    def test_pooling_axis_flatten_order_and_attention_mask(self):
        import torch

        class Model(torch.nn.Module):
            def forward(self, *, input_ids, attention_mask, use_cache):
                assert not torch.is_grad_enabled() and not self.training and not use_cache
                assert attention_mask.tolist() == [[1, 1, 1, 0]]
                return SimpleNamespace(last_hidden_state=torch.tensor(
                    [[[1, 11], [2, 12], [3, 13], [4, 14]]], dtype=torch.float32))

        class Tokenizer:
            eos_token = "<end>"

            def __call__(self, streams, **kwargs):
                assert streams == ["harmless"] and kwargs["max_length"] == 1024
                assert self.padding_side == "right" and self.pad_token == self.eos_token
                return {"input_ids": torch.tensor([[1, 2, 3, 0]]),
                        "attention_mask": torch.tensor([[1, 1, 1, 0]])}

        encoder = extraction.FrozenEncoder(Model(), Tokenizer())
        with patch.multiple(extraction, WIDTH=2, POSITIONS=2):
            self.assertEqual(struct.unpack("<4f", encoder.encode(("harmless",))[0]),
                             (2, 12, 4, 14))
            with self.assertRaisesRegex(ValueError, "nonempty"):
                encoder.encode((None,))

    def test_manifest_order_source_and_uniqueness(self):
        fields = tuple(f"slot {n}" for n in range(7))
        source = (",".join(("family", *STREAMS)) + "\n" + ",".join(("0", *fields))).encode()
        entry = {"row": 1, "family": 0, "group": digest(json.dumps(fields).encode())}
        splits = {"train": [entry], "validation": [], "test": []}
        manifest = {"version": 1, "stream_order": STREAMS, "source_sha256": digest(source),
                    "protocols": {"binary": {"splits": splits}}}

        def load(data=source):
            return extraction.dataset_rows(data, json.dumps(manifest).encode(), "binary")

        self.assertEqual(load(), [(1, fields)])
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            load(source + b"\n")
        splits["test"].append(entry)
        with self.assertRaisesRegex(ValueError, "repeated"):
            load()

    def test_cache_resume_integrity_and_masking(self):
        blocks = [bytes([n + 1]) * extraction.BLOCK_BYTES for n in range(7)]
        fields = tuple(map(str, range(7)))

        class Encoder:
            def encode(self, texts):
                if "interrupted" in texts:
                    raise RuntimeError("interrupted")
                return [blocks[int(text)] for text in texts]

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cache.sqlite"
            with closing(extraction.open_cache(path, "pin")) as cache:
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    extraction.extract([(1, fields), (2, (*fields[:5], "interrupted", "6"))],
                                       Encoder(), cache, 2)
                self.assertIsNone(extraction.cached_vector(cache, 2))
            with closing(extraction.open_cache(path, "pin")) as cache:
                self.assertEqual(extraction.extract([(1, fields), (2, fields)], Encoder(), cache, 2), 1)
                vector = extraction.cached_vector(cache, 1)
                self.assertEqual(len(vector) // 4, 344064)
                masked, bits = extraction.classifier_blocks(vector, (True,) * 7, (1,))
                self.assertEqual(bits, (True, False, True, True, True, True, True))
                self.assertEqual(masked[1], bytes(extraction.BLOCK_BYTES))
                self.assertEqual(masked[2], blocks[2])
                baseline, _ = extraction.classifier_blocks(vector, (True,) * 7, (1,),
                                                            empty_stream=blocks[0])
                self.assertEqual(baseline[1], blocks[0])
                self.assertIsNone(extraction.classifier_blocks(vector, (False,) * 7))
                with self.assertRaisesRegex(ValueError, "seven text streams"):
                    extraction.extract([(3, ("",) * 7)], Encoder(), cache, 1)
                cache.execute("UPDATE features SET hash='changed' WHERE row=1")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    extraction.cached_vector(cache, 1)
            with self.assertRaisesRegex(ValueError, "fingerprint"):
                extraction.open_cache(path, "different")

    def test_asset_verification_rejects_unpinned_files(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            files = {}
            for name in extraction.REQUIRED_ASSETS:
                (directory / name).write_bytes(b"synthetic")
                files[name] = {"bytes": 9, "sha256": digest(b"synthetic")}
            pins = {"revision": "a" * 40, "files": files}
            extraction.verify_assets(directory, pins)
            (directory / "pytorch_model.bin").write_bytes(b"unapproved")
            with self.assertRaisesRegex(ValueError, "exactly"):
                extraction.verify_assets(directory, pins)
