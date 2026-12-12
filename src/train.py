"""Train one experiment and save consistent validation and test artifacts."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

import joblib
from filelock import FileLock
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from sklearn.metrics import average_precision_score
import yaml

from .data.dataset import TransactionStore
from .data.features import CURRENT_NUMERIC
from .data.preprocess import TRAIN, VALIDATION, TEST_2018, TEST_2019
from .encode import tabular_matrix, training_subset
from .evaluate import evaluate, validation_thresholds
from .registry import write_json


def experiment_id(experiment):
    canonical = json.dumps(experiment, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode()).hexdigest()[:12]
    return f"{experiment['model']}-{digest}"


def _samples(store, experiment):
    seed = experiment.get("seed", 507)
    train = training_subset(store, store.positions(TRAIN), experiment["fraction"], seed)
    return train, {"2017": store.positions(VALIDATION), "2018": store.positions(TEST_2018),
                   "2019": store.positions(TEST_2019)}


def _fit_neural(store, train, validation, experiment, directory, device, threads):
    import torch
    from torch.utils.data import DataLoader

    from .architectures.data import Examples
    from .architectures.neural import MODEL_TYPES, loss_for_logits, model_factory, probabilities

    torch.manual_seed(experiment["seed"])
    torch.set_num_threads(threads)
    using_gpu = device.startswith("cuda")
    if using_gpu:
        torch.cuda.reset_peak_memory_stats(device)
    model_kind = experiment["model"]
    parameters = experiment["parameters"]
    representation = MODEL_TYPES[model_kind]
    scope, length = experiment["scope"], experiment["length"]
    full = experiment["feature_set"] == "full"
    categories = [len(store.encoders["categories"][field]) + 2 for field in store.category_fields(full)]
    numeric_width = len(CURRENT_NUMERIC)
    pretraining = None
    pretraining_details = None
    if representation == "tokenized":
        from .pretrain import checkpoint

        categories = store.token_cardinalities(full)
        pretraining_file = checkpoint(store, directory.parent / "pretrained",
                                      experiment.get("pretraining", {}), scope, length, full,
                                      experiment["seed"], device)
        pretraining = torch.load(pretraining_file, map_location="cpu", weights_only=True)
        pretraining_details = {"file": pretraining_file.name, **pretraining["budget"]}
    if representation == "tabular":
        numeric_width = len(store.feature_names(scope, full=full)) - len(categories)
    model = model_factory(model_kind, numeric_width, categories, parameters, pretraining).to(device)
    batch_size = int(parameters.get("batch_size", 256))
    workers = int(os.environ.get("BANKFRAUD_DATALOADER_WORKERS", parameters.get("workers", 0)))
    loader_args = {"batch_size": batch_size, "num_workers": workers, "pin_memory": using_gpu}

    def loader(positions, shuffle):
        examples = Examples(store, positions, representation, scope, length, full)
        return DataLoader(examples, shuffle=shuffle, persistent_workers=shuffle and workers > 0,
                          **loader_args)

    def infer(positions):
        predictions = []
        model.eval()
        with torch.inference_mode():
            for inputs, _ in loader(positions, False):
                features = (value.to(device, non_blocking=using_gpu) for value in inputs)
                predictions.append(probabilities(model(*features)).cpu().numpy())
        return np.concatenate(predictions)

    training = loader(train, True)
    optimizer = torch.optim.AdamW((parameter for parameter in model.parameters() if parameter.requires_grad),
                                  lr=parameters.get("learning_rate", 0.001))
    best = -1.0
    misses = 0
    weight_path = directory / "model.pt"
    for epoch in range(int(parameters.get("epochs", 5))):
        epoch_start = time.monotonic()
        model.train()
        for inputs, labels in training:
            optimizer.zero_grad(set_to_none=True)
            logits = model(*(value.to(device, non_blocking=using_gpu) for value in inputs))
            loss = loss_for_logits(logits, labels.to(device, non_blocking=using_gpu))
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            optimizer.step()
        if using_gpu:
            torch.cuda.synchronize(device)
        train_seconds = time.monotonic() - epoch_start
        ap = average_precision_score(store.target[validation], infer(validation))
        epoch_seconds = time.monotonic() - epoch_start
        print(f"{model_kind} epoch {epoch + 1}: validation AP={ap:.6f}, "
              f"training={len(train) / train_seconds:.0f} rows/s, "
              f"validation={epoch_seconds - train_seconds:.1f}s", flush=True)
        if ap > best:
            best = ap
            misses = 0
            torch.save({"state": model.state_dict(), "pretraining_config":
                        pretraining["config"] if pretraining is not None else None}, weight_path)
        else:
            misses += 1
            if misses >= parameters.get("patience", 2):
                break
    model.load_state_dict(torch.load(weight_path, map_location=device, weights_only=True)["state"])
    rng = np.random.default_rng(experiment["seed"])
    positions = rng.choice(validation, size=min(128, len(validation)), replace=False)
    example_values, _ = next(iter(DataLoader(
        Examples(store, positions, representation, scope, length, full), batch_size=len(positions)
    )))
    feature_names = (store.feature_names(scope, full=full) if representation == "tabular"
                     else CURRENT_NUMERIC + store.category_fields(full))
    write_json(directory / "importance.json", _neural_importance(
        model, probabilities, example_values, feature_names, representation, device
    ))
    return infer, {"representation": representation, "numeric_width": numeric_width,
                   "cardinalities": categories, "pretraining": pretraining_details,
                   "loader_workers": workers,
                   "gpu_name": torch.cuda.get_device_name(device) if using_gpu else None,
                   "training_peak_gpu_bytes": torch.cuda.max_memory_allocated(device) if using_gpu else None}


def _neural_importance(model, probabilities, example_values, feature_names, representation, device):
    import torch

    model.eval()
    inputs = [value.to(device) for value in example_values]
    field_inputs = inputs[:1] if representation == "tokenized" else inputs[:2]
    importance = {}
    names = iter(feature_names)
    with torch.inference_mode():
        baseline = probabilities(model(*inputs))
        for fields in field_inputs:
            for feature in range(fields.shape[-1]):
                target = fields[:, feature] if representation == "tabular" else fields[:, -1, feature]
                original = target.clone()
                target.copy_(original.roll(1))
                sensitivity = (probabilities(model(*inputs)) - baseline).abs().mean().item()
                target.copy_(original)
                importance[next(names)] = sensitivity
    return importance


def _fit_classical(store, train, validation, experiment, directory, device, threads):
    from .architectures import logistic, xgboost

    kind = experiment["model"]
    scope, length = experiment["scope"], experiment["length"]
    full = experiment["feature_set"] == "full"
    values, numeric_width, category_width = tabular_matrix(store, train, scope, length, full)
    names = store.feature_names(scope, full=full)
    val_values = None
    if kind == "xgboost":
        val_values, _, _ = tabular_matrix(store, validation, scope, length, full)
        model = xgboost.fit(values, store.target[train], val_values, store.target[validation],
                            names, xgboost.types(numeric_width, category_width), experiment["parameters"],
                            experiment["seed"], threads, device)
        model.save_model(directory / "model.ubj")
        gain = model.get_score(importance_type="gain")
        write_json(directory / "importance.json", {name: float(gain.get(name, 0)) for name in names})

        def score(batch):
            return xgboost.predict(model, batch)
    else:
        model = logistic.build(numeric_width, category_width, experiment["parameters"], experiment["seed"])
        model.fit(values, store.target[train])
        joblib.dump(model, directory / "model.joblib")
        expanded_names = model["encode"].get_feature_names_out(names)
        write_json(directory / "importance.json",
                   {name: float(abs(coefficient)) for name, coefficient in
                    zip(expanded_names, model["model"].coef_[0])})

        def score(batch):
            return model.predict_proba(batch)[:, 1]

    def infer(positions):
        if val_values is not None and positions is validation:
            return score(val_values)
        chunks = []
        for start in range(0, len(positions), 100_000):
            batch, _, _ = tabular_matrix(store, positions[start:start + 100_000], scope, length, full)
            chunks.append(score(batch))
        return np.concatenate(chunks)

    return infer, {"representation": "tabular", "numeric_width": numeric_width,
                   "category_width": category_width}


def train_experiment(store, work_dir, experiment, device, *, validation_only=False):
    if validation_only:
        experiment = experiment | {"validation_only": True}
    identifier = experiment_id(experiment)
    directory = work_dir / "models" / identifier
    directory.mkdir(parents=True, exist_ok=True)
    with FileLock(directory / ".training.lock"):
        return _train_bundle(store, work_dir, experiment, directory, device, validation_only)


def _train_bundle(store, work_dir, experiment, directory, device, validation_only):
    identifier = directory.name
    if (directory / "bundle.json").exists():
        print(f"Reusing {identifier}", flush=True)
        return identifier
    if experiment["model"] in ("xgboost", "logistic"):
        device = "cpu"
    prediction_dir = work_dir / "results" / "predictions" / identifier
    prediction_dir.mkdir(parents=True, exist_ok=True)
    train, splits = _samples(store, experiment)
    threads = int(os.environ.get("SLURM_CPUS_PER_TASK", "2"))
    print(f"{identifier}: {len(train):,} labeled training rows", flush=True)
    start = time.monotonic()
    fitter = _fit_classical if experiment["model"] in ("logistic", "xgboost") else _fit_neural
    infer, details = fitter(store, train, splits["2017"], experiment, directory, device, threads)
    elapsed = time.monotonic() - start
    validation_scores = infer(splits["2017"])
    thresholds = validation_thresholds(store.target[splits["2017"]], validation_scores)
    metrics = {}
    for year, positions in splits.items():
        if validation_only and year != "2017":
            continue
        start = time.monotonic()
        scores = validation_scores if year == "2017" else infer(positions)
        runtime = None if year == "2017" else time.monotonic() - start
        labels, identifiers = store.target[positions], store.row_id[positions]
        result = evaluate(labels, scores, identifiers, thresholds)
        result["inference_seconds"] = runtime
        result["inference_microseconds_per_row"] = None if runtime is None else runtime * 1e6 / len(labels)
        metrics[year] = result
        table = pa.table({"row_id": identifiers, "is_fraud": labels, "score": scores})
        destination = prediction_dir / f"{year}.parquet"
        temporary = destination.with_suffix(".tmp")
        pq.write_table(table, temporary, compression="zstd")
        temporary.replace(destination)
        print(f"{identifier} {year}: AP={result['ap']:.6f}, Recall@1%={result['recall_at_1pct']:.6f}", flush=True)

    shutil.copyfile(store.root / "encoders.json", directory / "encoders.json")
    names = list(store.feature_names(experiment["scope"], full=experiment["feature_set"] == "full"))
    if details["representation"] != "tabular":
        names = list(CURRENT_NUMERIC) + list(store.category_fields(experiment["feature_set"] == "full"))
    write_json(directory / "metrics.json", metrics)
    write_json(directory / "bundle.json", {
        "id": identifier, "dataset_revision": store.manifest["revision"], "experiment": experiment,
        "features": names, "train_size": len(train), "training_seconds": elapsed, "device": device,
        "validation_ap": metrics["2017"]["ap"], "thresholds": thresholds, **details,
    })
    return identifier


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--scope")
    parser.add_argument("--feature-set")
    parser.add_argument("--length", type=int)
    parser.add_argument("--fraction", type=float)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--validation-only", action="store_true")
    args = parser.parse_args()
    if args.device.startswith("cuda") and args.model in ("logistic", "xgboost"):
        parser.error("The current logistic and XGBoost backends run on CPU")
    config = yaml.safe_load(args.config.read_text())
    experiment = config["defaults"] | {k: v for k, v in {
        "model": args.model, "scope": args.scope, "feature_set": args.feature_set,
        "length": args.length, "fraction": args.fraction,
    }.items() if v is not None} | {
        "parameters": config["models"][args.model], "pretraining": config.get("pretraining", {}),
    }
    store = TransactionStore(args.work_dir / "data" / "processed" / "cardhistory")
    train_experiment(store, args.work_dir, experiment, args.device, validation_only=args.validation_only)


if __name__ == "__main__":
    main()
