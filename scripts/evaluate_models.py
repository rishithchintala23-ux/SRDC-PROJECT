"""Evaluate both synthetic heads on exactly the same withholding patterns."""

import argparse
import json
from pathlib import Path

import torch

from .classifier_training import TEST, evaluate, read_pilot, reload_head


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "pins", "baseline", "enhanced"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    data, identity = read_pilot(args.cache, args.pins, TEST)
    results = {}
    for name, enhanced in (("baseline", False), ("enhanced", True)):
        outcomes = evaluate(data, reload_head(getattr(args, name), identity, enhanced), enhanced)
        f1 = [item["metrics"]["f1"] for item in outcomes
              if item["withheld"] and item["metrics"] and item["metrics"]["f1"] is not None]
        results[name] = {"patterns": outcomes, "mean_withheld_f1": sum(f1) / len(f1) if f1 else None}
    print(json.dumps({"synthetic_only": True, "results": results}))


if __name__ == "__main__":
    main()
