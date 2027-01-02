"""Run a bounded offline encoder pilot on authored, harmless text."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import time

from .bounded_checkpoint_worker import MIB, run_bounded
from .extract_gpt2_features import (BLOCK_BYTES, STREAM_COUNT, cached_vector, digest, extract,
                                   load_encoder, open_cache, peak_rss_bytes, verify_assets)


# Named activities are fictional descriptions. Labels in the head smoke
# test are arbitrary engineering targets and carry no security meaning.
REPORTS = (
    ("Open a notebook", "txt", "Read theme", "Save notes", "txt", "Documents", "Notebook"),
    ("Read a photo", "png", "", "Copy a thumbnail", "png", "Pictures", "Gallery"),
    ("Start a timer", "", "Read locale", "", "", "Settings", "Clock"),
    ("Print a page", "", "Read printer choice", "Read letter", "pdf", "Documents", "Print"),
    ("Read calendar", "ics", "", "Save invitation", "ics", "Calendar", "Meeting"),
    ("Play music", "", "Read volume", "Read playlist", "m3u", "Music", "Album"),
    ("Open drawing", "svg", "Read palette", "Save shapes", "svg", "Art", "Canvas"),
    ("Display recipe", "", "Read font size", "Read cookbook", "html", "Recipes", "Soup"),
    ("Play slideshow", "", "Read display", "Open slides", "odp", "Slides", "Welcome"),
    ("Read local weather note", "txt", "", "Save forecast", "txt", "Notes", "Sunny"),
)


def pilot_identity(pins):
    from importlib.metadata import version

    return digest(json.dumps({
        "kind": "phase7d-synthetic-v1", "reports": REPORTS, "pins": pins,
        "encoder": digest(Path(__file__).with_name("extract_gpt2_features.py").read_bytes()),
        "versions": {name: version(name) for name in ("torch", "transformers", "safetensors")},
    }, sort_keys=True).encode())


def pilot(backbone, pins_path, cache_path):
    import torch

    torch.set_num_threads(4)
    pins = json.loads(pins_path.read_bytes())
    start = time.perf_counter()
    verify_assets(backbone, pins)
    verified = time.perf_counter()
    encoder = load_encoder(backbone)
    loaded = time.perf_counter()
    with closing(open_cache(cache_path, pilot_identity(pins))) as cache:
        if cached_vector(cache, 0) is None:
            empty = encoder.encode(("",))[0] * STREAM_COUNT
            with cache:
                cache.execute("INSERT INTO features VALUES (0, ?, ?)", (empty, digest(empty)))
        start_extract = time.perf_counter()
        encoded = extract(tuple(enumerate(REPORTS, 1)), encoder, cache, 1)
        elapsed = time.perf_counter() - start_extract
    return {"verification_seconds": verified - start, "load_seconds": loaded - verified,
            "extraction_seconds": elapsed, "new_samples": encoded,
            "seconds_per_sample": elapsed / encoded if encoded else None,
            "projected_seconds_for_1404": elapsed * 1404 / encoded if encoded == 10 else None,
            "peak_rss_bytes": peak_rss_bytes(), "output_dimensions": STREAM_COUNT * BLOCK_BYTES // 4,
            "cache_bytes": cache_path.stat().st_size, "finite_outputs": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("backbone", "pins", "cache"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    if any((p / ".git").exists() for p in args.cache.resolve().parents):
        parser.error("cache must be outside Git")
    code = """
import json
from pathlib import Path
def deny_socket(event, args):
    if event.startswith("socket."):
        raise PermissionError("offline worker")
sys.addaudithook(deny_socket)
sys.path.insert(0, sys.argv[1])
from scripts.run_synthetic_pilot import pilot
try:
    result = pilot(*map(Path, sys.argv[2:]))
except Exception as error:
    print(json.dumps({"error": type(error).__name__, "detail": str(error)[:500]}))
else:
    print(json.dumps(result))
"""
    result = run_bounded(code, [str(Path(__file__).resolve().parents[1]),
                               *(str(path.resolve()) for path in (args.backbone, args.pins, args.cache))],
                         memory_bytes=4096 * MIB, seconds=240)
    print(json.dumps(result))
    return int("error" in result or "error" in result.get("result", {}))


if __name__ == "__main__":
    raise SystemExit(main())
