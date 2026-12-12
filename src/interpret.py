"""Export benchmark tables and plots from completed model bundles."""

import argparse
import csv
import json
from pathlib import Path

import duckdb
import matplotlib
import numpy as np
import pyarrow.parquet as pq
from sklearn.metrics import precision_recall_curve
import yaml

from .benchmark import plan_experiments
from .registry import ModelRegistry

matplotlib.use("Agg")
import matplotlib.pyplot as plt


STATISTICS = ("rows", "frauds", "ap", "auprc", "auroc", "f1", "precision_at_1pct",
              "recall_at_1pct", "frauds_at_1pct", "fixed_review_rate", "fixed_hold_rate",
              "inference_seconds", "inference_microseconds_per_row")


def export(work_dir, config):
    tables = work_dir / "results" / "tables" / "benchmark"
    figures = work_dir / "results" / "figures" / "benchmark"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    registry = ModelRegistry(work_dir / "models")
    membership = {row["id"]: row["tasks"] for row in plan_experiments(config)}
    entries = [entry for entry in registry.entries() if entry["id"] in membership]
    if not entries:
        raise ValueError("No completed benchmark runs")
    rows, budgets, importance = [], [], []
    for entry in entries:
        identifier = entry["id"]
        experiment = entry["experiment"]
        root, _ = registry.get(identifier)
        metrics = json.loads((root / "metrics.json").read_text())
        for year, scores in metrics.items():
            record = {key: experiment[key] for key in ("model", "scope", "feature_set", "length", "fraction", "seed")}
            for task in membership[identifier]:
                rows.append({"task": task, "id": identifier, "year": year, **record,
                             **{key: scores.get(key) for key in STATISTICS}})
            budgets.extend({"id": identifier, "year": year, **review} for review in scores["review_budget"])
        path = root / "importance.json"
        if path.exists():
            method = {"xgboost": "gain", "logistic": "absolute_coefficient"}.get(
                experiment["model"], "validation_score_permutation"
            )
            importance.extend({"id": identifier, "method": method, "feature": field, "importance": value}
                              for field, value in json.loads(path.read_text()).items())
    for task in config["tasks"]:
        selected = [row for row in rows if row["task"] == task]
        if selected:
            save_csv(tables / f"{task}.csv", selected)
    save_csv(tables / "all_tasks.csv", rows)
    save_csv(tables / "review_budget.csv", budgets)
    if importance:
        save_csv(tables / "feature_importance.csv", importance)
    best_by_model = {}
    for entry in sorted(entries, key=lambda row: row["validation_ap"], reverse=True):
        best_by_model.setdefault(entry["experiment"]["model"], entry)
    plot_curves(work_dir, figures, best_by_model.values())
    plot_review_budget(figures, budgets, best_by_model.values())
    plot_efficiency(figures, rows)
    high_risk_summary(work_dir, tables, max(entries, key=lambda row: row["validation_ap"]))


def save_csv(path, rows):
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def plot_curves(work_dir, figures, entries):
    for year in ("2018", "2019"):
        fig, axis = plt.subplots(figsize=(8, 4.5), layout="constrained")
        for entry in entries:
            path = work_dir / "results" / "predictions" / entry["id"] / f"{year}.parquet"
            predictions = pq.read_table(path, columns=["is_fraud", "score"])
            precision, recall, _ = precision_recall_curve(
                predictions["is_fraud"].to_numpy(), predictions["score"].to_numpy()
            )
            samples = np.linspace(0, len(recall) - 1, min(2500, len(recall)), dtype=int)
            axis.plot(recall[samples], precision[samples], label=entry["experiment"]["model"])
        axis.set(xlabel="Recall", ylabel="Precision", title=f"{year} precision–recall")
        axis.legend(frameon=False)
        fig.savefig(figures / f"pr-{year}.png", dpi=160)
        plt.close(fig)


def plot_efficiency(figures, rows):
    for year in ("2018", "2019"):
        fig, axis = plt.subplots(figsize=(8, 4.5), layout="constrained")
        models = sorted({row["model"] for row in rows if row["task"] == "T4" and row["year"] == year})
        for model in models:
            selected = sorted((row["fraction"], row["ap"]) for row in rows
                              if row["task"] == "T4" and row["year"] == year and row["model"] == model)
            fractions, scores = zip(*selected)
            axis.plot(np.asarray(fractions) * 100, scores, marker="o", label=model)
        if models:
            axis.set(xscale="log", xlabel="Labeled training data (%)", ylabel="Average precision")
            axis.legend(frameon=False)
            fig.savefig(figures / f"data-efficiency-{year}.png", dpi=160)
        plt.close(fig)


def plot_review_budget(figures, rows, entries):
    for year in ("2018", "2019"):
        fig, axis = plt.subplots(figsize=(8, 4.5), layout="constrained")
        for entry in entries:
            selected = sorted((row["fraction"], row["recall"]) for row in rows
                              if row["id"] == entry["id"] and row["year"] == year)
            if selected:
                budgets, recalls = zip(*selected)
                axis.plot(np.asarray(budgets) * 100, recalls, marker="o",
                          label=entry["experiment"]["model"])
        axis.set(xlabel="Reviewed transactions (%)", ylabel="Fraction of frauds caught")
        axis.legend(frameon=False)
        fig.savefig(figures / f"review-budget-{year}.png", dpi=160)
        plt.close(fig)


def high_risk_summary(work_dir, tables, entry):
    from .data.dataset import TransactionStore

    store = TransactionStore(work_dir / "data" / "processed" / "cardhistory")
    raw_glob = str(work_dir / "data" / "raw" / "cardhistory_fraud" / "data" / "part-*.parquet")
    config = entry["experiment"]
    with duckdb.connect(config={"threads": 2}) as db:
        for year in ("2018", "2019"):
            predictions = work_dir / "results" / "predictions" / entry["id"] / f"{year}.parquet"
            top = db.execute("""
                SELECT row_id, score, is_fraud FROM read_parquet(?)
                ORDER BY score DESC, row_id LIMIT (SELECT (count(*) // 100)::BIGINT FROM read_parquet(?))
            """, [str(predictions), str(predictions)]).fetchnumpy()
            positions = store.row_id.searchsorted(top["row_id"])
            top["history_count"] = np.fromiter(
                (len(store.history.prior(position, config["scope"], config["length"])) for position in positions),
                dtype=np.int32, count=len(positions),
            )
            import pyarrow as pa

            db.register("reviewed", pa.table(top))
            rows = db.execute("""
                SELECT mcc, hour(timestamp) AS hour, count(*) AS reviewed,
                       sum(reviewed.is_fraud) AS caught, avg(amount) AS mean_amount,
                       avg(history_count) AS mean_model_history, avg(score) AS mean_score
                FROM read_parquet(?) AS tx JOIN reviewed USING (row_id)
                GROUP BY ALL ORDER BY reviewed DESC, mcc, hour
            """, [raw_glob])
            with (tables / f"high-risk-{year}.csv").open("w", newline="") as output:
                writer = csv.writer(output)
                writer.writerow([column[0] for column in rows.description])
                writer.writerows(rows.fetchall())
            db.unregister("reviewed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", required=True, type=Path)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    export(args.work_dir, yaml.safe_load(args.config.read_text()))


if __name__ == "__main__":
    main()
