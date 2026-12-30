"""Inventory local checkpoints and inspect pinned tensor-only state dictionaries."""

import argparse
from collections import OrderedDict
import hashlib
import json
from pathlib import Path
import re
import statistics
import sys
import time
from zipfile import is_zipfile


OFFICIAL_ORDER = ("api", "drop", "registry", "files", "extensions", "directories", "strings")
DEVELOPMENT_ORDER = ("api", "files", "extensions", "registry", "directories", "drop", "strings")
CHECKPOINT_SUFFIXES = {".pt", ".pth", ".bin", ".safetensors", ".ckpt"}
MAX_FILE_BYTES = 2 * 1024**3
HEADS = {
    "development-binary": (5376, 1024, 512, 2),
    "development-family": (5376, 2048, 1024, 512, 256, 12),
}


def linear_index(layer, widths):
    # The deep family head omits dropout after its last BatchNorm/ReLU pair.
    if widths == HEADS["development-family"] and layer == len(widths) - 2:
        return layer * 4 - 1
    return layer * 4


def ordered_report(report, order):
    """Accept normalized text only. None means unavailable; empty means observed idle."""
    if set(report) != set(order) or any(not isinstance(report[key], str) for key in order):
        raise ValueError("insufficient behavioral evidence: each stream must have observed text")
    return tuple(report[key] for key in order)


def inventory_file(path, stream):
    digest = hashlib.sha256()
    size = 0
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
        size += len(block)
    stream.seek(0)
    return {"file": path.name, "bytes": size, "sha256": digest.hexdigest()}


def head_shapes(widths):
    expected = {}
    for layer, (inputs, outputs) in enumerate(zip(widths, widths[1:])):
        index = linear_index(layer, widths)
        expected[f"network.{index}.weight"] = (outputs, inputs)
        expected[f"network.{index}.bias"] = (outputs,)
        if layer < len(widths) - 2:
            prefix = f"network.{index + 1}"
            for key in ("weight", "bias", "running_mean", "running_var"):
                expected[f"{prefix}.{key}"] = (outputs,)
            expected[f"{prefix}.num_batches_tracked"] = ()
    return expected


def architecture_candidates(shapes):
    candidates = [name for name, widths in HEADS.items() if shapes == head_shapes(widths)]
    width = shapes.get("gpt2model.wte.weight")
    if width != (50257, 768) or shapes.get("gpt2model.wpe.weight") != (1024, 768):
        return candidates
    head = shapes.get("fc1.weight", ())
    if len(head) != 2 or shapes.get("fc1.bias") != (head[0],):
        return candidates
    classes, features = head
    lstm_keys = {name for name in shapes if name.startswith("lstm.")}
    if classes in (2, 12) and features == 7 * 64 * 768 and not lstm_keys:
        candidates.append("reference-time-max-pool")
    if classes in (2, 12) and features > 0 and features % (7 * 1024) == 0 and not lstm_keys:
        candidates.append("official-hidden-max-or-average-pool")
    for expected_classes, hidden in ((2, 128), (12, 1024)):
        lstm = {
            "lstm.weight_ih_l0": (4 * hidden, 768),
            "lstm.weight_hh_l0": (4 * hidden, hidden),
            "lstm.bias_ih_l0": (4 * hidden,),
            "lstm.bias_hh_l0": (4 * hidden,),
        }
        if head == (expected_classes, 7 * hidden) and lstm_keys == lstm.keys():
            if all(shapes[name] == shape for name, shape in lstm.items()):
                candidates.append("official-lstm")
    return candidates


def restricted_load(torch, path, stream):
    if path.suffix.lower() == ".safetensors":
        from safetensors.torch import load

        return load(stream.read())
    version = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:\+[\w.]+)?", torch.__version__)
    if version is None or tuple(map(int, version.groups())) < (2, 6, 0):
        raise ValueError("restricted PyTorch loading requires a patched stable build (at least 2.6.0)")
    if not is_zipfile(stream):
        raise ValueError("legacy non-ZIP PyTorch serialization is unsupported")
    stream.seek(0)
    if torch.serialization.get_safe_globals():
        raise ValueError("restricted loader requires an empty user allowlist")
    return torch.load(stream, map_location="cpu", weights_only=True)


def tensor_metadata(torch, state):
    if type(state) not in (dict, OrderedDict) or not state:
        raise ValueError("expected a nonempty, flat tensor state dictionary")
    for name, value in state.items():
        if (
            not isinstance(name, str)
            or type(value) is not torch.Tensor
            or value.device.type != "cpu"
            or value.layout != torch.strided
            or value.is_quantized
        ):
            raise ValueError("expected string keys and dense, non-quantized CPU tensors")
    return {name: {"shape": list(value.shape), "dtype": str(value.dtype)}
            for name, value in sorted(state.items())}


def smoke_head(torch, state, candidate, repeats):
    """Exercise an eval-mode development head with synthetic embeddings only."""
    widths = HEADS[candidate]
    nn = torch.nn
    layers = []
    for index, (inputs, outputs) in enumerate(zip(widths, widths[1:])):
        layers.append(nn.Linear(inputs, outputs))
        if index < len(widths) - 2:
            # Dropout is identity in eval mode and keeps the original parameter indices.
            layers.extend((nn.BatchNorm1d(outputs), nn.ReLU()))
            if linear_index(index + 1, widths) == len(layers) + 1:
                layers.append(nn.Identity())
    model = nn.Module()
    model.network = nn.Sequential(*layers)
    model.load_state_dict(state, strict=True)
    model.eval()
    synthetic = torch.linspace(-1, 1, widths[0]).reshape(1, -1)
    timings = []
    with torch.inference_mode():
        expected = model.network(synthetic)
        if expected.shape != (1, widths[-1]) or not torch.isfinite(expected).all():
            raise ValueError("synthetic head forward returned invalid logits")
        for _ in range(repeats):
            start = time.perf_counter_ns()
            logits = model.network(synthetic)
            timings.append((time.perf_counter_ns() - start) / 1_000_000)
            if not torch.equal(expected, logits):
                raise ValueError("synthetic head forward was not repeatable")
    return {"scope": "head only, synthetic embeddings, no accuracy",
            "warm_runs": repeats, "median_ms": statistics.median(timings)}


def inspect_checkpoint(path, pinned_hash, repeats, threads):
    with path.open("rb") as stream:
        record = inventory_file(path, stream)
        if record["sha256"] != pinned_hash:
            raise ValueError("checkpoint SHA-256 did not match the supplied pin")
        if not 0 < record["bytes"] <= MAX_FILE_BYTES:
            raise ValueError("checkpoint exceeds the supported file size range")
        import torch

        torch.set_num_threads(threads)
        state = restricted_load(torch, path, stream)
    metadata = tensor_metadata(torch, state)
    shapes = {name: tuple(details["shape"]) for name, details in metadata.items()}
    candidates = architecture_candidates(shapes)
    record.update(torch_version=torch.__version__, tensors=metadata,
                  architecture_candidates=candidates, cpu_threads=threads,
                  logical_tensor_bytes=sum(t.numel() * t.element_size() for t in state.values()))
    if repeats:
        if len(candidates) != 1 or candidates[0] not in HEADS:
            raise ValueError("head smoke requires an exact supported development-head signature")
        record["smoke"] = smoke_head(torch, state, candidates[0], repeats)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory", type=Path, metavar="DIRECTORY")
    mode.add_argument("--inspect", type=Path, metavar="CHECKPOINT")
    parser.add_argument("--sha256", help="Expected SHA-256 from a trusted manifest")
    parser.add_argument("--isolated", action="store_true",
                        help="Confirm execution in an externally isolated offline environment")
    parser.add_argument("--approve-load", action="store_true",
                        help="Confirm explicit approval and independent provenance verification")
    parser.add_argument("--head-smoke", type=int, default=0, metavar="WARM_RUNS")
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args(argv)
    if args.inspect and (
        not args.isolated or not args.approve_load
        or not re.fullmatch(r"[a-fA-F0-9]{64}", args.sha256 or "")
    ):
        parser.error("--inspect requires --isolated, --approve-load and an independently verified --sha256")
    if not 0 <= args.head_smoke <= 1000 or not 1 <= args.threads <= 32:
        parser.error("expected 0–1000 warm runs and 1–32 CPU threads")
    try:
        if args.inventory:
            if not args.inventory.is_dir():
                raise FileNotFoundError(f"model directory unavailable: {args.inventory}")
            result = []
            for path in sorted(args.inventory.rglob("*")):
                if path.is_file() and path.suffix.lower() in CHECKPOINT_SUFFIXES:
                    with path.open("rb") as stream:
                        entry = inventory_file(path, stream)
                    entry["file"] = path.relative_to(args.inventory).as_posix()
                    result.append(entry)
        else:
            if args.inspect.suffix.lower() not in CHECKPOINT_SUFFIXES:
                raise ValueError("unsupported checkpoint file extension")
            result = inspect_checkpoint(args.inspect, args.sha256.lower(),
                                        args.head_smoke, args.threads)
    except Exception as exc:
        print(f"Validation stopped ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
