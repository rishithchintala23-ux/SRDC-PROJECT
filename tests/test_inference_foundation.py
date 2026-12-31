import json
import unittest

from scripts import validate_checkpoints as validator
from src.srdc.benchmark import benchmark
from src.srdc.inference import (
    BINARY_LABELS, FAMILY_LABELS, Classifier, ClassifierConfig, MockInferenceEngine,
)
from src.srdc.report import (
    BehavioralReport, DEVELOPMENT_ORDER, MAX_REPORT_BYTES, MAX_STREAM_BYTES, OFFICIAL_ORDER,
    SCHEMA_VERSION,
)


def payload(streams):
    return json.dumps({"schema": SCHEMA_VERSION, "streams": streams}).encode()


class InferenceFoundationTests(unittest.TestCase):
    def setUp(self):
        self.streams = {name: f"fixture for {name}" for name in OFFICIAL_ORDER}
        self.engine = MockInferenceEngine()
        self.config = ClassifierConfig("binary", "official-reference", BINARY_LABELS)
        self.classifier = Classifier(self.config, self.engine)

    def test_adapters_match_checkpoint_validation_contract(self):
        self.assertEqual(OFFICIAL_ORDER, validator.OFFICIAL_ORDER)
        self.assertEqual(DEVELOPMENT_ORDER, validator.DEVELOPMENT_ORDER)
        report = BehavioralReport.from_json(payload(self.streams))
        for name, order in (("official-reference", OFFICIAL_ORDER), ("development", DEVELOPMENT_ORDER)):
            self.assertEqual(report.ordered(name), tuple(self.streams[key] for key in order))

    def test_missing_is_distinct_from_observed_inactivity(self):
        for missing in ({}, {**self.streams, "strings": None}):
            result = self.classifier.classify(payload(missing))
            self.assertEqual(result["status"], "insufficient_evidence")
            self.assertIn("strings", result["error"]["missing_streams"])
            self.assertNotIn("scores", result)
        result = self.classifier.classify(payload(dict.fromkeys(OFFICIAL_ORDER, "")))
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["simulated"])

    def test_input_limits_and_bad_json(self):
        for raw in (b"x" * (MAX_REPORT_BYTES + 1),
                    payload({**self.streams, "api": "é" * MAX_STREAM_BYTES})):
            self.assertEqual(self.classifier.classify(raw)["status"], "input_too_large")
        for raw in (b"\xff", b'{"schema":"one","schema":"two"}', payload({"unexpected": ""}),
                    payload({**self.streams, "api": 123})):
            self.assertEqual(self.classifier.classify(raw)["status"], "invalid_report")

    def test_mock_is_deterministic_and_labelled_for_both_tasks(self):
        for task, labels in (("binary", BINARY_LABELS), ("family", FAMILY_LABELS)):
            classifier = Classifier(ClassifierConfig(task, "development", labels), self.engine)
            result = classifier.classify(payload(self.streams))
            self.assertEqual(result, classifier.classify(payload(dict(reversed(list(self.streams.items()))))))
            self.assertTrue(result["simulated"])
            self.assertIn("No ransomware detection", result["notice"])
            self.assertEqual(len(result["scores"]), len(labels))
            self.assertEqual(result["label"], labels[result["class_id"]])

    def test_bad_engine_outputs_return_structured_errors(self):
        class BrokenEngine(MockInferenceEngine):
            def scores(self, streams, config):
                return (float("nan"), 0.0)

        result = Classifier(self.config, BrokenEngine()).classify(payload(self.streams))
        self.assertEqual(result["status"], "engine_error")
        self.assertNotIn("scores", result)

    def test_benchmark_measures_only_mock_calls(self):
        result = benchmark(lambda: Classifier(self.config, self.engine), payload(self.streams), 3)
        self.assertTrue(result["simulated"])
        self.assertEqual(result["warm_runs"], 3)
        for key in ("cold_init_cpu_ms", "first_inference_wall_ms", "warm_wall_p95_ms"):
            self.assertGreaterEqual(result[key], 0)
        if result["process_peak_working_set_bytes"] is not None:
            self.assertGreater(result["process_peak_working_set_bytes"], 0)
