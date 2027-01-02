"""Matched linear-head training on the authored synthetic pilot cache."""

import argparse
from contextlib import closing
from itertools import combinations
import json
import math
import os
from pathlib import Path
import random
import tempfile

import numpy as np
import torch
from safetensors import safe_open
from safetensors.torch import save_file

from .extract_gpt2_features import (BLOCK_BYTES, STREAM_COUNT, VECTOR_BYTES, cached_vector,
                                    classifier_blocks, open_cache)
from .run_synthetic_pilot import pilot_identity


WIDTH = VECTOR_BYTES // 4
TRAIN = (1, 2, 3, 4, 5, 6)
VALIDATION = (7, 8)
TEST = (9, 10)


def model_for(enhanced, seed=42):
    torch.manual_seed(seed)
    baseline = torch.nn.Linear(WIDTH, 2)
    if not enhanced:
        return baseline
    model = torch.nn.Linear(WIDTH + STREAM_COUNT, 2)
    with torch.no_grad():
        model.weight[:, :WIDTH].copy_(baseline.weight)
        model.weight[:, WIDTH:].zero_()
        model.bias.copy_(baseline.bias)
    return model


def classifier_input(vector, available, withheld, enhanced, empty_stream):
    result = classifier_blocks(vector, available, withheld,
                               empty_stream=None if enhanced else empty_stream)
    if result is None:
        return None
    blocks, bits = result
    values = np.frombuffer(b"".join(blocks), dtype="<f4").copy()
    if enhanced:
        values = np.concatenate((values, np.asarray(bits, dtype=np.float32)))
    return torch.from_numpy(values)


def features(data, index, withheld, enhanced):
    vector, available = data[index]
    return classifier_input(vector, available, withheld, enhanced, data[0])


def label(index):
    return (index - 1) % 2


def read_pilot(cache_path, pins, indices):
    identity = pilot_identity(json.loads(pins.read_bytes()))
    with closing(open_cache(cache_path, identity)) as cache:
        empty = cached_vector(cache, 0)
        data = {index: (cached_vector(cache, index), (True,) * STREAM_COUNT) for index in indices}
    if empty is None or any(vector is None for vector, _ in data.values()):
        raise ValueError("synthetic pilot cache is incomplete")
    data[0] = empty[:BLOCK_BYTES]
    return data, identity


def batch(data, indices, masks, enhanced):
    vectors = [features(data, index, mask, enhanced) for index, mask in zip(indices, masks, strict=True)]
    pairs = [(vector, label(index)) for vector, index in zip(vectors, indices) if vector is not None]
    if not pairs:
        return None
    values, targets = zip(*pairs)
    return torch.stack(values), torch.tensor(targets)


def train(data, enhanced, *, epochs=6, batch_size=2, patience=2, seed=42):
    if not 1 <= epochs <= 100 or not 1 <= batch_size <= len(TRAIN) or patience < 1:
        raise ValueError("invalid training budget")
    model = model_for(enhanced, seed)
    initial = model.weight.detach().clone()
    order = random.Random(seed)
    masking = random.Random(seed)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-4)
    loss_fn = torch.nn.CrossEntropyLoss()
    best_state = None
    best = math.inf
    stale = 0
    history = []
    for epoch in range(epochs):
        model.train()
        ids = list(TRAIN)
        order.shuffle(ids)
        train_loss = 0.0
        seen = 0
        for start in range(0, len(ids), batch_size):
            indices = ids[start:start + batch_size]
            masks = [masking.sample(range(STREAM_COUNT), masking.randrange(4)) if enhanced else ()
                     for _ in indices]
            prepared = batch(data, indices, masks, enhanced)
            if prepared is None:
                continue
            values, targets = prepared
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(values), targets)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training loss")
            loss.backward()
            if not all(torch.isfinite(p.grad).all() for p in model.parameters()):
                raise ValueError("nonfinite gradients")
            optimizer.step()
            train_loss += loss.item() * len(targets)
            seen += len(targets)
        validation = batch(data, VALIDATION, [()] * len(VALIDATION), enhanced)
        if not seen or validation is None:
            raise ValueError("insufficient training or validation evidence")
        model.eval()
        with torch.inference_mode():
            validation_loss = loss_fn(model(validation[0]), validation[1]).item()
        if not math.isfinite(validation_loss):
            raise ValueError("nonfinite validation loss")
        history.append({"epoch": epoch + 1, "train_loss": train_loss / seen,
                        "validation_loss": validation_loss})
        if validation_loss < best:
            best = validation_loss
            best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
            stale = 0
        else:
            stale += 1
            if stale >= patience:
                break
    model.load_state_dict(best_state, strict=True)
    if torch.equal(initial, model.weight):
        raise ValueError("classifier weights did not update")
    return model.eval(), history


def export(model, output, identity, enhanced):
    if output.suffix != ".safetensors" or any((p / ".git").exists() for p in output.resolve().parents):
        raise ValueError("write a Safetensors model outside Git")
    metadata = {"kind": "synthetic-engineering-head-v1", "cache": identity,
                "arm": "enhanced" if enhanced else "baseline"}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / output.name
        save_file(model.state_dict(), staged, metadata)
        os.replace(staged, output)


def reload_head(path, identity, enhanced):
    model = model_for(enhanced)
    with safe_open(path, framework="pt", device="cpu") as artifact:
        if artifact.metadata() != {"kind": "synthetic-engineering-head-v1", "cache": identity,
                                   "arm": "enhanced" if enhanced else "baseline"}:
            raise ValueError("classifier provenance mismatch")
        expected = model.state_dict()
        if set(artifact.keys()) != expected.keys() or any(
                tuple(artifact.get_slice(k).get_shape()) != tuple(v.shape) for k, v in expected.items()):
            raise ValueError("classifier tensor contract mismatch")
        state = {key: artifact.get_tensor(key) for key in expected}
    if any(value.dtype != torch.float32 or not torch.isfinite(value).all() for value in state.values()):
        raise ValueError("invalid classifier tensor")
    model.load_state_dict(state, strict=True)
    return model.eval()


def metrics(truth, guesses):
    pairs = list(zip(truth, guesses, strict=True))
    if not pairs:
        return None
    tp = sum(y == p == 1 for y, p in pairs)
    tn = sum(y == p == 0 for y, p in pairs)
    fp = sum(y == 0 and p == 1 for y, p in pairs)
    fn = sum(y == 1 and p == 0 for y, p in pairs)
    def ratio(n, d):
        return n / d if d else None
    recall = ratio(tp, tp + fn)
    specificity = ratio(tn, tn + fp)
    return {"accuracy": (tp + tn) / len(pairs), "precision": ratio(tp, tp + fp),
            "recall": recall, "f1": ratio(2 * tp, 2 * tp + fp + fn),
            "balanced_accuracy": (recall + specificity) / 2
            if recall is not None and specificity is not None else None,
            "false_positive_rate": ratio(fp, fp + tn), "support": len(pairs)}


def evaluate(data, model, enhanced):
    results = []
    with torch.inference_mode():
        for count in range(4):
            for pattern in combinations(range(STREAM_COUNT), count):
                prepared = batch(data, TEST, [pattern] * len(TEST), enhanced)
                summary = None
                if prepared is not None:
                    logits = model(prepared[0])
                    if not torch.isfinite(logits).all():
                        raise ValueError("nonfinite evaluation logits")
                    summary = metrics(prepared[1].tolist(), logits.argmax(1).tolist())
                results.append({"withheld": pattern, "metrics": summary,
                                "abstained": len(TEST) - (summary["support"] if summary else 0)})
    return results


def train_cli(enhanced):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "pins", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--epochs", type=int, default=6)
    args = parser.parse_args()
    torch.set_num_threads(2)
    data, identity = read_pilot(args.cache, args.pins, TRAIN + VALIDATION)
    model, history = train(data, enhanced, epochs=args.epochs)
    export(model, args.output, identity, enhanced)
    reloaded = reload_head(args.output, identity, enhanced)
    if any(not torch.equal(value, reloaded.state_dict()[key]) for key, value in model.state_dict().items()):
        raise ValueError("head reload mismatch")
    print(json.dumps({"synthetic_only": True, "parameters": sum(p.numel() for p in model.parameters()),
                      "reload_verified": True, "epochs": history}))
