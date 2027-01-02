"""Create a private, deterministic split manifest for semantic CSV data."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from io import StringIO
from itertools import combinations
import json
from pathlib import Path


STREAMS = ("apiFeatures", "dropFeatures", "regFeatures", "filesFeatures",
           "filesEXTFeatures", "dirFeatures", "strFeatures")
HELD_OUT = frozenset({8, 9, 10, 11})
VERSION = 1


def digest(data):
    return hashlib.sha256(data).hexdigest()


def summarize(records):
    families = Counter(record["family"] for record in records)
    return {"rows": sum(families.values()), "goodware": families[0],
            "ransomware": sum(n for k, n in families.items() if k),
            "families": dict(sorted(families.items()))}


def partition(records, seed, held_out=False):
    splits = {"train": [], "validation": [], "test": []}
    strata = defaultdict(list)
    for record in records:
        family = record["family"]
        if held_out and family in HELD_OUT:
            splits["test"].append(record)
        else:
            strata[bool(family)].append(record)
    for positive, items in sorted(strata.items()):
        items.sort(key=lambda item: digest(f"{seed}:{item['group']}".encode()))
        n = len(items)
        names = ("train", "validation") if held_out and positive else tuple(splits)
        if n < len(names):
            raise ValueError("insufficient unique inputs for the requested binary split")
        validation = max(1, n * (20 if len(names) == 2 else 15) // 100)
        test = max(1, n * 15 // 100) if len(names) == 3 else 0
        train = n - validation - test
        splits["train"].extend(items[:train])
        splits["validation"].extend(items[train:train + validation])
        splits["test"].extend(items[train + validation:])
    for name, rows in splits.items():
        rows.sort(key=lambda row: row["row"])
        counts = summarize(rows)
        if not counts["goodware"] or not counts["ransomware"]:
            raise ValueError(f"{name} lacks one binary class")
    sets = [{row["group"] for row in rows} for rows in splits.values()]
    if any(a & b for a, b in combinations(sets, 2)):
        raise ValueError("identical features cross partitions")
    if held_out and any(row["family"] in HELD_OUT for name in ("train", "validation")
                        for row in splits[name]):
        raise ValueError("held-out ransomware family leaked into fitting data")
    return splits


def near_duplicate_pairs(features):
    """Flag tuples matching in six slots, with three shared nonblank slots."""
    pairs = set()
    for index in range(len(STREAMS)):
        sets = defaultdict(list)
        for group, values in features.items():
            prefix = values[:index] + values[index + 1:]
            if sum(bool(value) for value in prefix) >= 3:
                sets[prefix].append(group)
        for matches in sets.values():
            pairs.update(combinations(sorted(matches), 2))
    return pairs


def prepare(source, seed=42):
    reader = csv.DictReader(StringIO(source.decode("utf-8-sig"), newline=""))
    if reader.fieldnames != ["family", *STREAMS]:
        raise ValueError("expected the official family and seven-stream CSV schema")
    groups = defaultdict(list)
    before = []
    blank = [0] * len(STREAMS)
    for index, row in enumerate(reader, 1):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"malformed CSV record {index}")
        family = int(row["family"])
        if not 0 <= family <= 11:
            raise ValueError(f"invalid family ID at record {index}")
        values = tuple(row[name].strip() for name in STREAMS)
        for slot, value in enumerate(values):
            blank[slot] += not value
        identity = digest(json.dumps(values, ensure_ascii=False).encode("utf-8"))
        record = {"row": index, "family": family, "group": identity}
        groups[values].append(record)
        before.append(record)

    kept = []
    conflicts = []
    features = {}
    duplicates = 0
    empty = 0
    for values, rows in groups.items():
        if len({row["family"] for row in rows}) > 1:
            conflicts.append(rows)
        elif not any(values):
            empty += len(rows)
        else:
            kept.append(rows[0])
            features[rows[0]["group"]] = values
            duplicates += len(rows) - 1

    pairs = near_duplicate_pairs(features)
    protocols = {}
    for name in ("binary", "held_out_family"):
        if name == "held_out_family" and not any(row["family"] in HELD_OUT for row in kept):
            continue
        split = partition(kept, seed, name == "held_out_family")
        lookup = {row["group"]: part for part, rows in split.items() for row in rows}
        protocols[name] = {"splits": split,
                           "distribution": {part: summarize(rows) for part, rows in split.items()},
                           "exact_cross_partition_groups": 0,
                           "near_cross_partition_pairs": sum(lookup[a] != lookup[b] for a, b in pairs)}
    return {"version": VERSION, "seed": seed, "source_sha256": digest(source),
            "stream_order": STREAMS, "legacy_blank_coverage": "unknown",
            "before": summarize(before), "after": summarize(kept), "source_blank_counts": blank,
            "unique_feature_groups": len(groups), "duplicates_removed": duplicates,
            "empty_rows_excluded": empty, "conflicting_groups": conflicts,
            "near_duplicate_pairs": len(pairs), "protocols": protocols}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    output = args.output.resolve()
    if any((parent / ".git").exists() for parent in output.parents):
        parser.error("write the private manifest outside any Git checkout")
    if output == args.source.resolve():
        parser.error("output must differ from the original CSV")
    manifest = prepare(args.source.read_bytes(), args.seed)
    data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    with output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({"manifest_sha256": digest(data),
                      "summary": {k: v for k, v in manifest.items()
                                  if k not in {"conflicting_groups", "protocols"}},
                      "conflicting_groups": len(manifest["conflicting_groups"]),
                      "conflicting_rows": sum(map(len, manifest["conflicting_groups"])),
                      "protocols": {k: {key: val for key, val in v.items() if key != "splits"}
                                    for k, v in manifest["protocols"].items()}}))


if __name__ == "__main__":
    main()
