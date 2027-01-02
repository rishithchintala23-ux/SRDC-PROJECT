import csv
from io import StringIO
import unittest

from scripts.prepare_dataset import HELD_OUT, STREAMS, prepare
from scripts.research_features import enhanced_features, withholding_patterns


def fixture():
    sink = StringIO()
    writer = csv.writer(sink)
    writer.writerow(("family", *STREAMS))
    for label in (0, 1, 8):
        for index in range(8):
            writer.writerow((label, f"{label}-{index}", "drop", "registry", "", "", "", ""))
    writer.writerow((0, " 0-0 ", "drop", "registry", "", "", "", ""))
    for label in (0, 1):
        writer.writerow((label, "conflict", "drop", "registry", "", "", "", ""))
    for label in (1, 8):
        writer.writerow((label, "family-conflict", "drop", "registry", "", "", "", ""))
    return sink.getvalue().encode()


class DatasetPreparationTests(unittest.TestCase):
    def test_deterministic_cleaning_and_stream_order(self):
        source = fixture()
        result = prepare(source)
        self.assertEqual(result, prepare(source))
        self.assertEqual(result["stream_order"], (
            "apiFeatures", "dropFeatures", "regFeatures", "filesFeatures",
            "filesEXTFeatures", "dirFeatures", "strFeatures"))
        self.assertEqual(result["before"]["rows"], 29)
        self.assertEqual(result["after"]["rows"], 24)
        self.assertEqual(result["duplicates_removed"], 1)
        self.assertEqual(len(result["conflicting_groups"]), 2)
        self.assertEqual(result["legacy_blank_coverage"], "unknown")

    def test_leakage_and_held_out_families(self):
        for name, protocol in prepare(fixture())["protocols"].items():
            splits = protocol["splits"]
            rows = [row for split in splits.values() for row in split]
            self.assertEqual(len({r["group"] for r in rows}), len(rows))
            self.assertEqual({r["row"] for r in rows}, set(range(1, 25)))
            if name == "held_out_family":
                self.assertTrue(all(row["family"] not in HELD_OUT
                                    for part in ("train", "validation") for row in splits[part]))
                self.assertEqual({row["family"] for row in splits["test"]}, {0, 8})

    def test_withheld_information_is_excluded(self):
        self.assertEqual([len(withholding_patterns(i)) for i in range(4)], [1, 7, 21, 35])
        blocks = [(float(i),) for i in range(7)]
        availability = (True, True, False, True, True, True, True)
        masked = enhanced_features(blocks, availability, (1,))
        self.assertEqual(masked, (0., 0., 0., 3., 4., 5., 6., 1, 0, 0, 1, 1, 1, 1))
        blocks[1:3] = [(1000.,), (2000.,)]
        self.assertEqual(enhanced_features(blocks, availability, (1,)), masked)
        self.assertIsNone(enhanced_features(blocks, (False,) * 7))
