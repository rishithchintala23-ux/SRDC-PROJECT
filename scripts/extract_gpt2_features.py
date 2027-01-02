"""Extract private, resumable SRDC features using an approved local backbone."""

import argparse
from contextlib import closing
import csv
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

if __package__:
    from .prepare_dataset import HELD_OUT, STREAMS, VERSION, digest
else:
    from prepare_dataset import HELD_OUT, STREAMS, VERSION, digest


POSITIONS = 64
WIDTH = 768
TOKENS = 1024
STREAM_COUNT = len(STREAMS)
BLOCK_BYTES = WIDTH * POSITIONS * 4
VECTOR_BYTES = STREAM_COUNT * BLOCK_BYTES
REQUIRED_ASSETS = {"config.json", "model.safetensors", "vocab.json", "merges.txt"}
OPTIONAL_ASSETS = {"tokenizer_config.json", "tokenizer.json", "special_tokens_map.json"}


def dataset_rows(source, manifest_bytes, protocol):
    manifest = json.loads(manifest_bytes)
    if (manifest["version"] not in (VERSION, 2) or manifest["stream_order"] != list(STREAMS)
            or manifest["source_sha256"] != digest(source)):
        raise ValueError("dataset fingerprint or stream contract mismatch")
    reader = csv.DictReader(StringIO(source.decode("utf-8-sig"), newline=""))
    if reader.fieldnames != ["family", *STREAMS]:
        raise ValueError("invalid dataset columns")
    rows = list(reader)
    groups = set()
    indices = set()
    components = {}
    selected = []
    for part in ("train", "validation", "test"):
        for entry in manifest["protocols"][protocol]["splits"][part]:
            index = entry["row"]
            if type(index) is not int or not 1 <= index <= len(rows) or index in indices:
                raise ValueError("invalid or repeated source row")
            row = rows[index - 1]
            if None in row or any(value is None for value in row.values()):
                raise ValueError("malformed source row")
            fields = tuple(row[name] for name in STREAMS)
            family = int(row["family"])
            group = digest(json.dumps(tuple(text.strip() for text in fields),
                                      ensure_ascii=False).encode("utf-8"))
            if not any(text.strip() for text in fields) or group in groups or (
                    entry["group"] != group or entry["family"] != family or not 0 <= family <= 11):
                raise ValueError("manifest row identity, family or split mismatch")
            if protocol == "held_out_family" and family and (family in HELD_OUT) != (part == "test"):
                raise ValueError("held-out-family split mismatch")
            if manifest["version"] == 2:
                component = entry["component"]
                if not isinstance(component, str) or components.setdefault(component, part) != part:
                    raise ValueError("similarity component crosses partitions")
            indices.add(index)
            groups.add(group)
            selected.append((index, fields))
    if not selected:
        raise ValueError("manifest contains no rows")
    return selected


def verify_assets(directory, pins):
    revision = pins["revision"]
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("expected an immutable model revision")
    files = pins["files"]
    if not REQUIRED_ASSETS <= files.keys() <= REQUIRED_ASSETS | OPTIONAL_ASSETS:
        raise ValueError("invalid approved asset inventory")
    if {path.name for path in directory.iterdir()} != files.keys():
        raise ValueError("model directory must contain exactly the approved assets")
    for name, info in files.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != info["bytes"]:
            raise ValueError(f"model asset size or type mismatch: {name}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != info["sha256"]:
                raise ValueError(f"model asset fingerprint mismatch: {name}")


class FrozenEncoder:
    def __init__(self, model, tokenizer):
        self.model = model.cpu().eval().requires_grad_(False)
        self.tokenizer = tokenizer
        self.tokenizer.padding_side = "right"
        self.tokenizer.truncation_side = "right"
        self.tokenizer.pad_token = self.tokenizer.eos_token

    def encode(self, streams):
        import torch
        from torch.nn.functional import adaptive_max_pool1d

        if not streams or any(not isinstance(text, str) for text in streams):
            raise ValueError("expected a nonempty batch of text streams")
        tokens = self.tokenizer(list(streams), padding="max_length", truncation=True,
                                max_length=TOKENS, return_tensors="pt")
        with torch.inference_mode():
            hidden = self.model(input_ids=tokens["input_ids"],
                                attention_mask=tokens["attention_mask"],
                                use_cache=False).last_hidden_state
            pooled = adaptive_max_pool1d(hidden.transpose(1, 2), POSITIONS)
            if pooled.shape != (len(streams), WIDTH, POSITIONS) or not torch.isfinite(pooled).all():
                raise ValueError("invalid pooled dimensions or nonfinite features")
            # The reference head flattens [positions, hidden], per stream.
            return [item.contiguous().numpy().astype("<f4", copy=False).tobytes()
                    for item in pooled.transpose(1, 2).float()]


def load_encoder(directory):
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1")
    from transformers import GPT2Model, GPT2Tokenizer

    tokenizer = GPT2Tokenizer.from_pretrained(directory, local_files_only=True,
                                              trust_remote_code=False)
    model, info = GPT2Model.from_pretrained(directory, local_files_only=True,
                                            use_safetensors=True, output_loading_info=True,
                                            trust_remote_code=False)
    if (info.get("missing_keys") or info.get("mismatched_keys") or info.get("error_msgs")
            or set(info.get("unexpected_keys", ())) - {"lm_head.weight"}):
        raise ValueError("weights do not match the GPT-2 backbone")
    if (model.config.n_embd, model.config.n_layer, model.config.n_head,
            model.config.n_positions, model.config.vocab_size) != (WIDTH, 12, 12, TOKENS, 50257):
        raise ValueError("unexpected GPT-2 backbone configuration")
    if tokenizer.vocab_size != 50257 or len(tokenizer) != 50257 or tokenizer.eos_token_id != 50256:
        raise ValueError("unexpected GPT-2 tokenizer vocabulary or EOS")
    return FrozenEncoder(model, tokenizer)


def open_cache(path, fingerprint):
    cache = sqlite3.connect(path)
    try:
        with cache:
            cache.execute("CREATE TABLE IF NOT EXISTS metadata (id INTEGER PRIMARY KEY, fingerprint TEXT)")
            cache.execute("CREATE TABLE IF NOT EXISTS features (row INTEGER PRIMARY KEY, data BLOB, hash TEXT)")
            cache.execute("INSERT OR IGNORE INTO metadata VALUES (1, ?)", (fingerprint,))
            if cache.execute("SELECT fingerprint FROM metadata WHERE id=1").fetchone() != (fingerprint,):
                raise ValueError("cache fingerprint mismatch")
        return cache
    except Exception:
        cache.close()
        raise


def cached_vector(cache, index):
    record = cache.execute("SELECT data, hash FROM features WHERE row=?", (index,)).fetchone()
    if record is None:
        return None
    data, checksum = record
    if not isinstance(data, bytes) or len(data) != VECTOR_BYTES or digest(data) != checksum:
        raise ValueError("cached feature checksum or size mismatch")
    return data


def classifier_blocks(vector, available, withheld=(), *, empty_stream=None):
    """Return only permitted blocks plus availability, or None for no evidence.

    Pass a separately encoded empty stream for the baseline. The enhanced arm
    uses zero blocks and can append the returned bits to its classifier input.
    """
    if (len(vector) != VECTOR_BYTES or len(available) != STREAM_COUNT
            or any(type(bit) is not bool for bit in available)):
        raise ValueError("invalid cached vector or availability")
    withheld = frozenset(withheld)
    if any(type(slot) is not int or not 0 <= slot < STREAM_COUNT for slot in withheld):
        raise ValueError("invalid withheld slot")
    if empty_stream is not None and len(empty_stream) != BLOCK_BYTES:
        raise ValueError("invalid baseline empty representation")
    keep = tuple(bit and slot not in withheld for slot, bit in enumerate(available))
    if not any(keep):
        return None
    replacement = bytes(BLOCK_BYTES) if empty_stream is None else empty_stream
    return (tuple(vector[slot * BLOCK_BYTES:(slot + 1) * BLOCK_BYTES] if bit else replacement
                  for slot, bit in enumerate(keep)), keep)


def extract(rows, encoder, cache, batch_size):
    """Commit one complete sample at a time, allowing safe restart."""
    if type(batch_size) is not int or not 1 <= batch_size <= 7:
        raise ValueError("stream batch size must be 1–7")
    encoded = 0
    for index, streams in rows:
        if (len(streams) != STREAM_COUNT or any(not isinstance(text, str) for text in streams)
                or not any(text.strip() for text in streams)):
            raise ValueError("expected seven text streams with usable evidence")
        if cached_vector(cache, index) is not None:
            continue
        blocks = []
        for start in range(0, STREAM_COUNT, batch_size):
            batch = streams[start:start + batch_size]
            result = encoder.encode(batch)
            if len(result) != len(batch) or any(len(block) != BLOCK_BYTES for block in result):
                raise ValueError("unexpected encoded stream size")
            blocks.extend(result)
        data = b"".join(blocks)
        with cache:
            cache.execute("INSERT INTO features VALUES (?, ?, ?)", (index, data, digest(data)))
        encoded += 1
    return encoded


def peak_rss_bytes():
    if os.name == "nt":
        import ctypes as c
        from ctypes import wintypes as w

        class MemoryCounters(c.Structure):
            _fields_ = [("size", w.DWORD), ("faults", w.DWORD), ("peak", c.c_size_t),
                        ("other", c.c_size_t * 7)]

        counters = MemoryCounters()
        counters.size = c.sizeof(counters)
        query = c.WinDLL("kernel32").K32GetProcessMemoryInfo
        query.argtypes = [w.HANDLE, c.POINTER(MemoryCounters), w.DWORD]
        return counters.peak if query(w.HANDLE(-1), c.byref(counters), counters.size) else None
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("backbone", type=Path)
    parser.add_argument("asset_pins", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--protocol", choices=("binary", "held_out_family"), default="binary")
    parser.add_argument("--limit", type=int, required=True)
    parser.add_argument("--batch-size", type=int, choices=range(1, 8), default=1)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("limit must be positive")
    if any((parent / ".git").exists() for parent in args.cache.resolve().parents):
        parser.error("cache must be outside Git checkouts")
    manifest = args.manifest.read_bytes()
    rows = dataset_rows(args.dataset.read_bytes(), manifest, args.protocol)
    pins = json.loads(args.asset_pins.read_bytes())
    directory = args.backbone.resolve(strict=True)
    verify_assets(directory, pins)
    from importlib.metadata import version

    fingerprint = digest(json.dumps({
        "contract": 1, "implementation": digest(Path(__file__).read_bytes()),
        "manifest": digest(manifest), "protocol": args.protocol, "assets": pins,
        "batch_size": args.batch_size, "versions": {
            name: version(name) for name in ("torch", "transformers", "safetensors", "numpy")},
    }, sort_keys=True).encode())
    with closing(open_cache(args.cache, fingerprint)) as cache:
        started = time.perf_counter()
        encoder = load_encoder(directory)
        loaded = time.perf_counter()
        if cached_vector(cache, 0) is None:
            empty = encoder.encode(("",))[0] * STREAM_COUNT
            with cache:
                cache.execute("INSERT INTO features VALUES (0, ?, ?)", (empty, digest(empty)))
        extraction_started = time.perf_counter()
        extracted = extract(rows[:args.limit], encoder, cache, args.batch_size)
    finished = time.perf_counter()
    elapsed = finished - extraction_started
    print(json.dumps({"new_samples": extracted, "requested_samples": min(len(rows), args.limit),
                      "dimensions": STREAM_COUNT * WIDTH * POSITIONS,
                      "total_seconds": finished - started, "load_seconds": loaded - started,
                      "extraction_seconds": elapsed,
                      "seconds_per_new_sample": elapsed / extracted if extracted else None,
                      "estimated_full_seconds": elapsed * len(rows) / extracted
                      if extracted and extracted == min(len(rows), args.limit) else None,
                      "peak_rss_bytes": peak_rss_bytes(),
                      "cache_bytes": args.cache.stat().st_size, "fingerprint": fingerprint}))


if __name__ == "__main__":
    main()
