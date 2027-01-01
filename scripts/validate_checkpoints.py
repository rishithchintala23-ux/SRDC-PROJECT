"""Inventory local checkpoints and inspect pinned tensor-only state dictionaries."""

import argparse
from collections import OrderedDict
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import struct
import sys
import time
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile


OFFICIAL_ORDER = ("api", "drop", "registry", "files", "extensions", "directories", "strings")
DEVELOPMENT_ORDER = ("api", "files", "extensions", "registry", "directories", "drop", "strings")
CHECKPOINT_SUFFIXES = {".pt", ".pth", ".bin", ".safetensors", ".ckpt"}
MAX_FILE_BYTES = 2 * 1024**3
MAX_EXPANDED_BYTES = 2 * 1024**3
MAX_METADATA_BYTES = 2 * 1024**2
MAX_TENSORS = 4096
MAX_RANK = 8
MAX_DIMENSION = 1_000_000
DTYPE_BYTES = {"F16": 2, "BF16": 2, "F32": 4, "F64": 8, "I64": 8, "BOOL": 1}
TORCH_DTYPES = {
    "torch.float16": "F16", "torch.bfloat16": "BF16", "torch.float32": "F32",
    "torch.float64": "F64", "torch.int64": "I64", "torch.bool": "BOOL",
}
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


def tensor_size(name, shape, dtype):
    if not name or len(name) > 512 or any(ord(char) < 32 for char in name):
        raise ValueError("invalid tensor name")
    if not isinstance(shape, (list, tuple)) or len(shape) > MAX_RANK or any(
        type(dim) is not int or not 0 <= dim <= MAX_DIMENSION for dim in shape
    ):
        raise ValueError("unsupported tensor shape")
    if dtype not in DTYPE_BYTES:
        raise ValueError("unsupported tensor dtype")
    if dtype == "I64" and (not name.endswith(".num_batches_tracked") or shape not in ([], ())):
        raise ValueError("I64 is supported only for scalar BatchNorm counters")
    if dtype == "BOOL" and not name.endswith(".attn.bias"):
        raise ValueError("BOOL is supported only for legacy attention masks")
    return math.prod(shape) * DTYPE_BYTES[dtype]


def zip_preflight(stream):
    """Bound the directory before ZipFile builds its entry list."""
    size = stream.seek(0, 2)
    if size < 22:
        raise ValueError("legacy non-ZIP PyTorch serialization is unsupported")
    stream.seek(size - 22)
    magic, disk, start_disk, disk_count, count, length, offset, comment = struct.unpack(
        "<4s4H2IH", stream.read(22)
    )
    if magic != b"PK\x05\x06":
        raise ValueError("legacy non-ZIP or noncanonical ZIP serialization is unsupported")
    if disk or start_disk or comment or disk_count != count:
        raise ValueError("unsupported ZIP directory layout")
    gap = size - 22 - offset - length
    if not 1 <= count <= MAX_TENSORS + 16 or not 1 <= length <= MAX_METADATA_BYTES:
        raise ValueError("ZIP directory exceeds metadata budget")
    if gap == 76:
        stream.seek(offset + length)
        # PyTorch emits a fixed-size ZIP64 trailer even for small state dictionaries.
        end = struct.unpack("<4sQ2H2I4Q", stream.read(56))
        locator = struct.unpack("<4sIQI", stream.read(20))
        if (end[0:2] != (b"PK\x06\x06", 44)
                or end[4:] != (0, 0, count, count, length, offset)
                or locator != (b"PK\x06\x07", 0, offset + length, 1)):
            raise ValueError("inconsistent ZIP64 directory")
    elif gap != 0:
        raise ValueError("unsupported ZIP directory offsets")
    elif size >= 42:
        stream.seek(size - 42)
        if stream.read(4) == b"PK\x06\x07":
            raise ValueError("unexpected ZIP64 locator")
    try:
        with ZipFile(stream) as archive:
            entries = archive.infolist()
            if len(entries) != count:
                raise ValueError("inconsistent ZIP entry count")
            seen = set()
            roots = set()
            total = 0
            metadata = 0
            for entry in entries:
                root, delimiter, member = entry.orig_filename.partition("/")
                roots.add(root)
                storage = re.fullmatch(r"data/[0-9]+", member)
                if (
                    not delimiter or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", root)
                    or root in (".", "..") or entry.filename != entry.orig_filename
                    or member in seen or entry.flag_bits & 1
                    or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
                    or not 0 <= entry.header_offset < offset
                    or entry.compress_size > offset - entry.header_offset
                    or (not storage and member not in {
                        "data.pkl", "byteorder", "version", ".data/serialization_id",
                        ".format_version", ".storage_alignment",
                    })
                ):
                    raise ValueError("unsupported PyTorch ZIP member")
                seen.add(member)
                total += entry.file_size
                if not storage:
                    metadata += entry.file_size
            if len(roots) != 1 or "data.pkl" not in seen:
                raise ValueError("expected a single PyTorch state archive")
            if total > MAX_EXPANDED_BYTES or metadata > MAX_METADATA_BYTES:
                raise ValueError("expanded ZIP size exceeds budget")
            if sum(name.startswith("data/") for name in seen) > MAX_TENSORS:
                raise ValueError("ZIP storage count exceeds budget")
    except BadZipFile as exc:
        raise ValueError("malformed ZIP directory") from exc
    stream.seek(0)


def unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate safetensors header key")
        result[key] = value
    return result


def safetensors_preflight(stream):
    size = stream.seek(0, 2)
    stream.seek(0)
    length = int.from_bytes(stream.read(8), "little")
    if not 0 < length <= min(MAX_METADATA_BYTES, size - 8):
        raise ValueError("invalid safetensors header length")
    header = json.loads(stream.read(length), object_pairs_hook=unique_json_object)
    if not isinstance(header, dict):
        raise ValueError("invalid safetensors header")
    metadata = header.pop("__metadata__", {})
    if not isinstance(metadata, dict) or any(not isinstance(v, str) for v in metadata.values()):
        raise ValueError("invalid safetensors metadata")
    if not 1 <= len(header) <= MAX_TENSORS:
        raise ValueError("safetensors tensor count exceeds budget")
    payload = size - 8 - length
    spans = []
    for name, tensor in header.items():
        if not isinstance(tensor, dict) or set(tensor) != {"dtype", "shape", "data_offsets"}:
            raise ValueError("invalid safetensors tensor descriptor")
        dtype, shape, span = tensor["dtype"], tensor["shape"], tensor["data_offsets"]
        if not isinstance(dtype, str) or not isinstance(shape, list):
            raise ValueError("invalid safetensors tensor descriptor")
        expected = tensor_size(name, shape, dtype)
        if (
            not isinstance(span, list) or len(span) != 2
            or any(type(index) is not int for index in span)
            or not 0 <= span[0] <= span[1] <= payload
            or span[1] - span[0] != expected
        ):
            raise ValueError("invalid safetensors tensor offsets")
        spans.append(span)
    cursor = 0
    for start, end in sorted(spans):
        if start != cursor:
            raise ValueError("safetensors offsets contain gaps or overlaps")
        cursor = end
    if cursor != payload or payload > MAX_EXPANDED_BYTES:
        raise ValueError("safetensors payload size exceeds budget or contains trailing bytes")
    stream.seek(0)


def restricted_load(torch, path, stream):
    if path.suffix.lower() == ".safetensors":
        safetensors_preflight(stream)
        from safetensors.torch import load

        return load(stream.read())
    version = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:\+[\w.]+)?", torch.__version__)
    if version is None or tuple(map(int, version.groups())) < (2, 6, 0):
        raise ValueError("restricted PyTorch loading requires a patched stable build (at least 2.6.0)")
    zip_preflight(stream)
    if torch.serialization.get_safe_globals():
        raise ValueError("restricted loader requires an empty user allowlist")
    return torch.load(stream, map_location="cpu", weights_only=True)


def tensor_metadata(torch, state):
    if type(state) not in (dict, OrderedDict) or not state:
        raise ValueError("expected a nonempty, flat tensor state dictionary")
    if len(state) > MAX_TENSORS:
        raise ValueError("tensor count exceeds budget")
    logical_bytes = 0
    for name, value in state.items():
        if (
            not isinstance(name, str)
            or type(value) is not torch.Tensor
            or value.device.type != "cpu"
            or value.layout != torch.strided
            or value.is_quantized
        ):
            raise ValueError("expected string keys and dense, non-quantized CPU tensors")
        logical_bytes += tensor_size(name, tuple(value.shape), TORCH_DTYPES.get(str(value.dtype)))
        if logical_bytes > MAX_EXPANDED_BYTES:
            raise ValueError("logical tensor size exceeds budget")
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


def inspect_checkpoint(path, pinned_hash, repeats):
    """Inspect one artifact in a dedicated worker process."""
    with path.open("rb") as stream:
        if not 0 < stream.seek(0, 2) <= MAX_FILE_BYTES:
            raise ValueError("checkpoint exceeds the supported file size range")
        stream.seek(0)
        record = inventory_file(path, stream)
        if record["sha256"] != pinned_hash:
            raise ValueError("checkpoint SHA-256 did not match the supplied pin")
        if not 0 < record["bytes"] <= MAX_FILE_BYTES:
            raise ValueError("checkpoint exceeds the supported file size range")
        import torch

        state = restricted_load(torch, path, stream)
    metadata = tensor_metadata(torch, state)
    shapes = {name: tuple(details["shape"]) for name, details in metadata.items()}
    candidates = architecture_candidates(shapes)
    record.update(torch_version=torch.__version__, tensors=metadata,
                  architecture_candidates=candidates, cpu_threads=torch.get_num_threads(),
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
    parser.add_argument("--expected-head", choices=HEADS)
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
            if __name__ != "__main__":
                raise ValueError("inspection requires a standalone checkpoint worker process")
            import torch

            # Scope these process-wide settings to the standalone CLI only.
            torch.set_num_threads(args.threads)
            torch.serialization.clear_safe_globals()
            result = inspect_checkpoint(args.inspect, args.sha256.lower(), args.head_smoke)
            if args.expected_head and result["architecture_candidates"] != [args.expected_head]:
                raise ValueError("checkpoint does not match the expected development head")
    except Exception as exc:
        print(f"Validation stopped ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
