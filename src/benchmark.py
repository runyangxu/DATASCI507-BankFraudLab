"""Plan and run the four benchmark tasks without duplicate experiments."""

import argparse
from itertools import product
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import yaml

from .data.dataset import TransactionStore
from .registry import write_json
from .train import experiment_id, train_experiment


CONTINUE_BATCH = 75
BLOCKED_BATCH = 76


def run_serial_batch(planned, config_path, work_dir, device, minutes, failures_path):
    """Use one GPU allocation for multiple isolated, resumable experiments."""
    seconds = minutes * 60
    slurm_end = os.environ.get("SLURM_JOB_END_TIME")
    if slurm_end:
        seconds = min(seconds, int(slurm_end) - time.time() - 300)
    deadline = time.monotonic() + seconds
    failures = json.loads(failures_path.read_text()) if failures_path.exists() else {}

    def unfinished():
        return [record for record in planned
                if not (work_dir / "models" / record["id"] / "bundle.json").is_file()]

    remaining = unfinished()
    print(f"{len(remaining)} GPU configurations outstanding at batch start", flush=True)
    for record in remaining:
        identifier = record["id"]
        if failures.get(identifier, 0) >= 2:
            continue
        available = deadline - time.monotonic()
        if available < 40 * 60:
            print("Finishing allocation with a time buffer", flush=True)
            break
        print(f"Starting {identifier}; {available / 60:.0f} minutes available", flush=True)
        command = [sys.executable, "-m", "src.benchmark", "--config", str(config_path),
                   "--work-dir", str(work_dir), "--device", device, "--run-id", identifier]
        with subprocess.Popen(command, start_new_session=True) as child:
            try:
                exit_code = child.wait(timeout=available)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
                print(f"Deferred {identifier} to the next allocation after reaching the time budget", flush=True)
                break
        if exit_code:
            failures[identifier] = failures.get(identifier, 0) + 1
            write_json(failures_path, failures)
            print(f"Failed {identifier} with exit {exit_code}; continuing to the next configuration", flush=True)

    remaining = unfinished()
    print(f"{len(remaining)} GPU configurations outstanding at batch end", flush=True)
    if not remaining:
        return 0
    return CONTINUE_BATCH if any(failures.get(row["id"], 0) < 2 for row in remaining) else BLOCKED_BATCH


def plan_experiments(config, model_names=None, task_names=None):
    task_names = task_names or tuple(config["tasks"])
    model_names = model_names or tuple(config["models"])
    planned = {}
    for task in task_names:
        factors = config["tasks"][task]
        dimensions = tuple(factors)
        for levels in product(*(factors[field] for field in dimensions)):
            settings = config["defaults"] | dict(zip(dimensions, levels))
            for model in model_names:
                experiment = settings | {
                    "model": model, "parameters": config["models"][model],
                    "pretraining": config.get("pretraining", {}),
                }
                key = experiment_id(experiment)
                record = planned.setdefault(key, {"id": key, "experiment": experiment, "tasks": []})
                record["tasks"].append(task)
    return list(planned.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--model", action="append")
    parser.add_argument("--task", action="append")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--shard-index", type=int, default=0)
    execution = parser.add_mutually_exclusive_group()
    execution.add_argument("--run-id")
    execution.add_argument("--batch-minutes", type=int)
    parser.add_argument("--failures-file", type=Path)
    args = parser.parse_args()
    if not 0 <= args.shard_index < args.shards:
        parser.error("--shard-index must be between 0 and --shards minus 1")
    config = yaml.safe_load(args.config.read_text())
    models = args.model
    if args.device.startswith("cuda"):
        if models and set(models).intersection(("logistic", "xgboost")):
            parser.error("The current logistic and XGBoost backends run on CPU")
        models = models or [name for name in config["models"] if name not in ("logistic", "xgboost")]
    planned = plan_experiments(config, models, args.task)
    print(f"{len(planned)} distinct experiments", flush=True)
    if args.batch_minutes is not None:
        if args.batch_minutes <= 40 or args.failures_file is None:
            parser.error("Batch execution needs more than 40 minutes and a --failures-file")
        return run_serial_batch(planned, args.config, args.work_dir, args.device,
                                args.batch_minutes, args.failures_file)
    if args.run_id:
        planned = [record for record in planned if record["id"] == args.run_id]
        if not planned:
            parser.error(f"Unknown configuration ID {args.run_id}")
    elif args.plan_only or args.shards == 1:
        output = args.work_dir / "results" / "benchmark_plan.json"
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json(output, planned)
    if args.plan_only:
        return
    store = TransactionStore(args.work_dir / "data" / "processed" / "cardhistory")
    for record in planned[args.shard_index::args.shards]:
        train_experiment(store, args.work_dir, record["experiment"], args.device)


if __name__ == "__main__":
    sys.exit(main())
