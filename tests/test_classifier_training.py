import tempfile
from pathlib import Path
import unittest

import torch

from scripts.classifier_training import (BLOCK_BYTES, WIDTH, classifier_input, evaluate, export,
                                         model_for, reload_head, train)
from scripts.group_similarity_splits import assign, clusters, prepare_grouped
from tests.test_dataset_preparation import fixture


class ClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.threads = torch.get_num_threads()
        torch.set_num_threads(2)

    @classmethod
    def tearDownClass(cls):
        torch.set_num_threads(cls.threads)

    def test_masking_and_abstention(self):
        mask = (True, True, False, True, True, True, True)
        block = torch.ones(BLOCK_BYTES // 4).numpy().tobytes()
        zero = bytes(BLOCK_BYTES)
        original = block * 7
        changed = block + zero * 2 + block * 4
        for enhanced in (False, True):
            a = classifier_input(original, mask, (1,), enhanced, zero)
            b = classifier_input(changed, mask, (1,), enhanced, zero)
            self.assertTrue(torch.equal(a, b))
            self.assertEqual(a.numel(), WIDTH + (7 if enhanced else 0))
            self.assertTrue(torch.equal(model_for(enhanced)(a), model_for(enhanced)(b)))
            self.assertIsNone(classifier_input(original, (False,) * 7, (), enhanced, zero))
        self.assertEqual(a[-7:].tolist(), [1, 0, 0, 1, 1, 1, 1])

    def test_train_export_reload_and_evaluate(self):
        data = {i: (torch.full((WIDTH,), i / 10000).numpy().tobytes(), (True,) * 7)
                for i in range(1, 11)}
        data[0] = bytes(BLOCK_BYTES)
        with tempfile.TemporaryDirectory() as folder:
            for enhanced in (False, True):
                path = Path(folder) / "fixture.safetensors"
                model, history = train(data, enhanced, epochs=2)
                self.assertEqual(len(history), 2)
                export(model, path, "synthetic", enhanced)
                reloaded = reload_head(path, "synthetic", enhanced)
                self.assertTrue(torch.equal(model.weight, reloaded.weight))
                results = evaluate(data, reloaded, enhanced)
                self.assertEqual(len(results), 64)
                for item in results:
                    self.assertEqual(item["metrics"]["support"], 2)
                    for key, value in item["metrics"].items():
                        if key != "support" and value is not None:
                            self.assertTrue(0 <= value <= 1)

    def test_similarity_components_and_partition_invariants(self):
        a = "one two three four five six seven eight nine ten"
        b = a + " eleven"
        c = b + " twelve"
        fields = ("drop", "read registry", "files", "", "", "")
        mapping, count = clusters({key: (value, *fields) for key, value in zip("abc", (a, b, c))})
        self.assertEqual(count, 2)
        self.assertEqual(len(set(mapping.values())), 1)
        manifest = prepare_grouped(fixture())
        self.assertEqual(manifest, prepare_grouped(fixture()))
        for protocol in manifest["protocols"].values():
            self.assertEqual(protocol["cross_partition_components"], 0)
            self.assertEqual(protocol["exact_cross_partition_groups"], 0)

    def test_similarity_group_crossing_held_out_boundary_is_quarantined(self):
        components = {str(i): [{"row": i, "component": str(i), "family": family}]
                      for i, family in enumerate((0, 0, 0, 1, 1, 8), 1)}
        components["mixed"] = [{"row": 7, "component": "mixed", "family": 1},
                               {"row": 8, "component": "mixed", "family": 8}]
        result = assign(components, 42, True)
        self.assertEqual([row["row"] for row in result["quarantine"][0]["rows"]], [7, 8])
        self.assertEqual(result["quarantine"][0]["reason"], "held-out family boundary")
