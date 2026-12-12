"""Train and reuse a TabBERT checkpoint for matching information constraints."""

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import torch
from filelock import FileLock
from torch.utils.data import DataLoader, Dataset

from .architectures.neural import MaskedPretraining, TabBERTEncoder
from .data.dataset import TransactionStore
from .data.preprocess import TRAIN


class UnlabeledSequences(Dataset):
    def __init__(self, store, positions, scope, length, full):
        self.store = store
        self.positions = positions
        self.scope = scope
        self.length = length
        self.full = full

    def __len__(self):
        return len(self.positions)

    def __getitem__(self, index):
        tokens, valid = self.store.tokenized(self.positions[index], self.scope, self.length,
                                             full=self.full, min_history_split=TRAIN)
        return tokens.astype(np.int64), valid


def checkpoint(store, root, settings, scope, length, full, seed, device):
    config = {"width": 64, "heads": 4, "depth": 2, "dropout": 0.1} | settings.get("encoder", {})
    budget = int(settings.get("examples", 250_000))
    epochs = int(settings.get("epochs", 3))
    batch_size = int(settings.get("batch_size", 64))
    learning_rate = float(settings.get("learning_rate", 0.001))
    inputs = {"config": config, "requested_examples": budget, "epochs": epochs, "scope": scope,
              "length": length, "full": full, "seed": seed, "revision": store.manifest["revision"],
              "batch_size": batch_size, "learning_rate": learning_rate}
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()[:16]
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"tabbert-{digest}.pt"
    with FileLock(path.with_suffix(".lock")):
        return _fit_checkpoint(path, store, inputs, device)


def _fit_checkpoint(path, store, inputs, device):
    if path.exists():
        return path

    config, scope, length, full, seed, budget, epochs, batch_size, learning_rate = (
        inputs[key] for key in ("config", "scope", "length", "full", "seed", "requested_examples",
                                "epochs", "batch_size", "learning_rate")
    )
    torch.manual_seed(seed)
    eligible = store.positions(TRAIN, supervised=False)
    count = min(budget, len(eligible))
    rows = np.random.default_rng(seed).choice(eligible, count, replace=False)
    examples = UnlabeledSequences(store, rows, scope, length, full)
    using_gpu = device.startswith("cuda")
    workers = int(os.environ.get("BANKFRAUD_DATALOADER_WORKERS", "0"))
    loader = DataLoader(examples, batch_size=batch_size, shuffle=True, num_workers=workers,
                        pin_memory=using_gpu, persistent_workers=workers > 0)
    cardinalities = store.token_cardinalities(full)
    model = MaskedPretraining(TabBERTEncoder(cardinalities, **config), cardinalities, config["width"]).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=learning_rate)
    for epoch in range(epochs):
        average = 0.0
        for tokens, valid in loader:
            optimizer.zero_grad(set_to_none=True)
            loss = model(tokens.to(device, non_blocking=using_gpu), valid.to(device, non_blocking=using_gpu))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
            average += loss.item()
        print(f"TabBERT {epoch + 1}/{epochs} masked loss={average / len(loader):.5f}", flush=True)
    temporary = path.with_suffix(".tmp")
    torch.save({"config": config, "encoder": model.encoder.cpu().state_dict(),
                "budget": inputs | {"observed_current_events": count}}, temporary)
    temporary.replace(path)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--examples", type=int, default=250_000)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--length", type=int, default=32)
    parser.add_argument("--scope", default="all_user")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=507)
    args = parser.parse_args()
    print(checkpoint(TransactionStore(args.dataset), args.output, {"examples": args.examples, "epochs": args.epochs},
                     args.scope, args.length, args.full, args.seed, args.device))


if __name__ == "__main__":
    main()
