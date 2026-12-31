"""CPU benchmark harness for a fresh process and an injected inference factory."""

import argparse
import json
import math
import platform
import statistics
import sys
import time

from .inference import BINARY_LABELS, Classifier, ClassifierConfig, MockInferenceEngine
from .report import OFFICIAL_ORDER, SCHEMA_VERSION


def peak_process_bytes():
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset
    if sys.platform in ("linux", "darwin"):
        import resource

        scale = 1 if sys.platform == "darwin" else 1024
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale
    return None


def timed(call):
    wall_start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()
    result = call()
    return result, (time.perf_counter_ns() - wall_start) / 1e6, (
        time.process_time_ns() - cpu_start
    ) / 1e6


def benchmark(factory, payload: bytes, warm_runs: int = 30):
    """Measure factory, first call, warm calls and process-lifetime peak working set."""
    if not 1 <= warm_runs <= 1000:
        raise ValueError("warm_runs must be between 1 and 1000")
    classifier, cold_wall, cold_cpu = timed(factory)

    def infer():
        result = classifier.classify(payload)
        if result["status"] != "ok":
            raise ValueError("Benchmark input or engine failed inference")
        return result

    first, first_wall, first_cpu = timed(infer)
    warm = [timed(infer)[1:] for _ in range(warm_runs)]
    wall, cpu = map(sorted, zip(*warm))
    p95 = math.ceil(0.95 * warm_runs) - 1
    return {
        "engine": first["engine"], "simulated": first["simulated"],
        "platform": platform.platform(), "python": platform.python_version(),
        "cold_init_wall_ms": cold_wall, "cold_init_cpu_ms": cold_cpu,
        "first_inference_wall_ms": first_wall, "first_inference_cpu_ms": first_cpu,
        "warm_runs": warm_runs, "warm_wall_median_ms": statistics.median(wall),
        "warm_wall_p95_ms": wall[p95], "warm_cpu_median_ms": statistics.median(cpu),
        "warm_cpu_p95_ms": cpu[p95], "process_peak_working_set_bytes": peak_process_bytes(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Benchmark synthetic reports with simulated inference")
    parser.add_argument("--warm-runs", type=int, default=30, choices=range(1, 1001),
                        metavar="1..1000")
    args = parser.parse_args(argv)
    payload = json.dumps({"schema": SCHEMA_VERSION, "streams": dict.fromkeys(
        OFFICIAL_ORDER, "synthetic observation"
    )}).encode()
    config = ClassifierConfig("binary", "official-reference", BINARY_LABELS)
    result = benchmark(lambda: Classifier(config, MockInferenceEngine()), payload, args.warm_runs)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
