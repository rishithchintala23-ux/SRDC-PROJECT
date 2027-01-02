"""Prepare a private version-2 manifest using conservative similarity groups."""

import argparse
from collections import defaultdict
import csv
from io import StringIO
from itertools import combinations
import json
from pathlib import Path

from .prepare_dataset import HELD_OUT, STREAMS, digest, near_duplicate_pairs, prepare, summarize


def clusters(features):
    parent = dict.fromkeys(features)
    for key in parent:
        parent[key] = key

    def root(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    edges = 0
    for a, b in sorted(near_duplicate_pairs(features)):
        left, right = next((x, y) for x, y in zip(features[a], features[b]) if x != y)
        x, y = (set(value.casefold().split()) for value in (left, right))
        if len(x & y) * 10 >= len(x | y) * 9:
            lower, upper = sorted((root(a), root(b)))
            parent[upper] = lower
            edges += 1
    return {key: root(key) for key in parent}, edges


def assign(components, seed, heldout):
    splits = {"train": [], "validation": [], "test": []}
    buckets = defaultdict(list)
    quarantine = []
    for component, records in components.items():
        classes = {bool(row["family"]) for row in records}
        hold = {row["family"] in HELD_OUT for row in records}
        if len(classes) > 1 or (heldout and len(hold) > 1):
            quarantine.append({"reason": "mixed binary labels" if len(classes) > 1
                               else "held-out family boundary", "rows": records})
        elif heldout and hold == {True}:
            splits["test"].extend(records)
        else:
            buckets[classes.pop()].append((component, records))
    for positive, groups in buckets.items():
        fractions = (80, 20, 0) if heldout and positive else (70, 15, 15)
        total = sum(len(rows) for _, rows in groups)
        targets = {part: total * fraction for part, fraction in zip(splits, fractions) if fraction}
        groups.sort(key=lambda group: (-len(group[1]), digest(f"{seed}:{group[0]}".encode())))
        unused = set(targets)
        for index, (_, rows) in enumerate(groups):
            choices = (part for part in targets
                       if len(groups) - index > len(unused) or part in unused)
            part = max(choices, key=targets.get)
            splits[part].extend(rows)
            targets[part] -= 100 * len(rows)
            unused.discard(part)
    sets = [{row["component"] for row in rows} for rows in splits.values()]
    if any(left & right for left, right in combinations(sets, 2)):
        raise ValueError("similarity component crosses partitions")
    summary = {}
    for part, rows in splits.items():
        rows.sort(key=lambda row: row["row"])
        summary[part] = summarize(rows)
        if not summary[part]["goodware"] or not summary[part]["ransomware"]:
            raise ValueError("insufficient support for both binary classes")
        if heldout and any(row["family"] and (row["family"] in HELD_OUT) != (part == "test")
                           for row in rows):
            raise ValueError("held-out family boundary violated")
    return {"splits": splits, "distribution": summary, "quarantine": quarantine,
            "exact_cross_partition_groups": 0, "cross_partition_components": 0}


def prepare_grouped(source, seed=42):
    manifest = prepare(source, seed)
    rows = list(csv.DictReader(StringIO(source.decode("utf-8-sig"), newline="")))
    records = [record for part in manifest["protocols"]["binary"]["splits"].values() for record in part]
    features = {record["group"]: tuple(rows[record["row"] - 1][slot].strip() for slot in STREAMS)
                for record in records}
    mapping, edges = clusters(features)
    components = defaultdict(list)
    for record in records:
        component = mapping[record["group"]]
        components[component].append({**record, "component": component})
    manifest.update(version=2, similarity_rule={"shared_slots": 6, "shared_nonblank_minimum": 3,
                                                "token_jaccard_minimum": 0.9},
                    similarity_edges=edges, similarity_components=len(components),
                    protocols={"binary": assign(components, seed, False),
                               "held_out_family": assign(components, seed, True)})
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if any((p / ".git").exists() for p in args.output.resolve().parents):
        parser.error("manifest must stay outside Git")
    manifest = prepare_grouped(args.source.read_bytes())
    data = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    with args.output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({"sha256": digest(data), "edges": manifest["similarity_edges"],
                      "components": manifest["similarity_components"], "protocols": {
                          key: {"distribution": value["distribution"],
                                "quarantined": sum(len(g["rows"]) for g in value["quarantine"])}
                          for key, value in manifest["protocols"].items()}}))


if __name__ == "__main__":
    main()
