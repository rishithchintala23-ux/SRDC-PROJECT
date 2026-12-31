"""Configurable classification with explicit simulation metadata."""

from dataclasses import dataclass
import hashlib
import json
import math
from typing import Protocol

from .report import BehavioralReport, FEATURE_ORDERS, ReportError

BINARY_LABELS = ("Goodware", "Ransomware")
FAMILY_LABELS = (
    "Goodware", "Citroni", "CryptLocker", "CryptoWall", "KOLLAH", "Kovter",
    "Locker", "MATSNU", "PGPCODER", "Reveton", "TeslaCrypt", "Trojan-Ransom",
)


@dataclass(frozen=True)
class ClassifierConfig:
    task: str
    adapter: str
    labels: tuple[str, ...]

    def __post_init__(self):
        size = {"binary": 2, "family": 12}.get(self.task)
        if (
            self.adapter not in FEATURE_ORDERS or len(self.labels) != size
            or any(not isinstance(label, str) or not label.strip() for label in self.labels)
            or len(set(self.labels)) != size
        ):
            raise ValueError("Invalid classifier task, adapter or label mapping")


class InferenceEngine(Protocol):
    name: str
    simulated: bool

    def scores(self, streams: tuple[str, ...], config: ClassifierConfig) -> tuple[float, ...]:
        """Return one finite, uncalibrated score per configured class."""


class MockInferenceEngine:
    name = "srdc-mock-v1"
    simulated = True

    def scores(self, streams, config):
        payload = json.dumps([config.task, config.adapter, streams], ensure_ascii=True).encode()
        digest = hashlib.sha256(payload).digest()
        return tuple(byte / 255 for byte in digest[:len(config.labels)])


class Classifier:
    def __init__(self, config: ClassifierConfig, engine: InferenceEngine):
        self.config = config
        self.engine = engine

    def classify(self, payload: bytes) -> dict:
        result = {
            "task": self.config.task, "engine": self.engine.name,
            "simulated": self.engine.simulated,
        }
        if self.engine.simulated:
            result["notice"] = "Simulated output. No ransomware detection was performed."
        try:
            streams = BehavioralReport.from_json(payload).ordered(self.config.adapter)
        except ReportError as exc:
            return dict(result, status=exc.code, error={
                "message": str(exc), "missing_streams": list(exc.missing),
            })
        try:
            scores = self.engine.scores(streams, self.config)
            if len(scores) != len(self.config.labels) or not all(map(math.isfinite, scores)):
                raise ValueError("Invalid engine scores")
            index = max(range(len(scores)), key=scores.__getitem__)
            return dict(result, status="ok", class_id=index, label=self.config.labels[index],
                        scores=list(scores), score_kind="uncalibrated")
        except Exception:
            return dict(result, status="engine_error", error={"message": "Inference failed"})
