"""Select hyperparameters by 2017 validation AP only."""

import argparse
from itertools import product
import json
from pathlib import Path

import yaml

from .data.dataset import TransactionStore
from .registry import write_json
from .train import train_experiment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text())
    grid = config.get("tuning", {}).get(args.model, {})
    store = TransactionStore(args.work_dir / "data" / "processed" / "cardhistory")
    results = []
    for values in product(*grid.values()):
        parameters = config["models"][args.model] | dict(zip(grid, values))
        settings = config["defaults"] | {"model": args.model, "parameters": parameters,
                                         "pretraining": config.get("pretraining", {})}
        identifier = train_experiment(store, args.work_dir, settings, args.device, validation_only=True)
        bundle = json.loads((args.work_dir / "models" / identifier / "bundle.json").read_text())
        results.append({"id": identifier, "parameters": parameters, "validation_ap": bundle["validation_ap"]})
    report = args.work_dir / "results" / "tables" / f"tuning-{args.model}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    write_json(report, sorted(results, key=lambda row: row["validation_ap"], reverse=True))


if __name__ == "__main__":
    main()
