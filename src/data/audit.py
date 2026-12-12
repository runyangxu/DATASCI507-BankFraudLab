"""Audit the pinned CardHistory-Fraud transaction Parquet files."""

import argparse
import csv
import json
import os
from pathlib import Path

import duckdb
import matplotlib

from .download import REVISION

matplotlib.use("Agg")
import matplotlib.pyplot as plt


US_STATES = (
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS "
    "MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY"
).split()
YEARS = (2017, 2018, 2019)


def write_table(db, directory, name, query):
    result = db.execute(query)
    with (directory / f"{name}.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(column[0] for column in result.description)
        while rows := result.fetchmany(10_000):
            writer.writerows(rows)


def verify_release(root):
    manifest = json.loads((root / "download_manifest.json").read_text())
    fingerprint = json.loads((root / "FINGERPRINT.json").read_text())
    if manifest["revision"] != REVISION:
        raise ValueError(f"Expected release {REVISION}, found {manifest['revision']}")
    hashes = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
    paths = [f"data/part-{index:02d}.parquet" for index in range(13)]
    release_paths = paths + ["episodes.parquet", "reissues.parquet"]
    mismatched = [
        path for path in release_paths
        if path in fingerprint["sha256_files"]
        and hashes.get(path) != fingerprint["sha256_files"][path]
    ]
    if mismatched:
        raise ValueError(f"Publisher SHA-256 mismatch: {mismatched}")
    if any(path not in fingerprint["sha256_files"] for path in paths):
        raise ValueError("Publisher fingerprint is missing a transaction shard")
    return [str(root / path) for path in paths], fingerprint


def prepare_views(db, paths):
    db.read_parquet(paths).create_view("raw_transactions")
    state_codes = ", ".join(f"'{code}'" for code in US_STATES)
    db.execute(f"""
        CREATE VIEW transactions AS
        SELECT *,
            year(timestamp) AS txn_year,
            CASE
                WHEN year(timestamp) < 2012 THEN 'warmup'
                WHEN year(timestamp) <= 2016 THEN 'train'
                WHEN year(timestamp) = 2017 THEN 'validation'
                WHEN year(timestamp) = 2018 THEN 'test_2018'
                WHEN year(timestamp) = 2019 THEN 'test_2019'
                ELSE 'outside'
            END AS project_split,
            CASE
                WHEN is_fraud = 0 THEN 'legit'
                WHEN scenario = 'IBM''s original fraud' THEN 'ibm_original'
                WHEN is_fraud = 1 AND origin = 'added' THEN 'added_fraud'
                ELSE 'unclassified'
            END AS label_source,
            CASE
                WHEN lower(trim(use_chip)) = 'online transaction' THEN 'online'
                WHEN nullif(trim(merchant_state), '') IS NULL
                  OR upper(trim(merchant_state)) IN ('NA', 'N/A', 'NONE', 'NULL')
                  THEN 'unknown'
                WHEN upper(trim(merchant_state)) IN ({state_codes}) THEN 'domestic'
                ELSE 'foreign'
            END AS geography
        FROM raw_transactions
    """)


def validate_data(db, fingerprint):
    rows, frauds, cards, bad_labels, null_times = db.execute("""
        SELECT count(*), count_if(is_fraud = 1), count(DISTINCT card),
            count_if(label_source = 'unclassified'), count_if(timestamp IS NULL)
        FROM transactions
    """).fetchone()
    expected = tuple(fingerprint[key] for key in ("rows", "frauds", "cards"))
    if (rows, frauds, cards) != expected or bad_labels or null_times:
        raise ValueError(
            f"Invalid data: {rows=}, {frauds=}, {cards=}, {bad_labels=}, {null_times=}; "
            f"publisher totals: {expected}"
        )
    actual = dict(db.execute("SELECT scenario, count(*) FROM transactions GROUP BY scenario").fetchall())
    scenarios = {name: counts["rows"] for name, counts in fingerprint["per_scenario"].items()}
    if actual != scenarios:
        raise ValueError("Scenario counts differ from the publisher fingerprint")


def write_overview(db, tables):
    write_table(db, tables, "overview", """
        SELECT count(*) AS transactions, count(DISTINCT "user") AS users,
            count(DISTINCT card) AS cards, min(timestamp) AS first_transaction,
            max(timestamp) AS last_transaction, count_if(is_fraud = 1) AS frauds
        FROM transactions
    """)
    for dimension in ("txn_year", "project_split"):
        write_table(db, tables, dimension, f"""
            SELECT {dimension}, count(*) AS transactions, count_if(is_fraud = 1) AS all_fraud,
                count_if(label_source = 'ibm_original') AS ibm_original_fraud,
                count_if(label_source = 'added_fraud') AS added_fraud,
                count_if(scenario = 'attempt on a blocked card') AS blocked_card_fraud,
                avg(is_fraud) AS raw_fraud_rate,
                count_if(label_source = 'added_fraud') / nullif(
                    count_if(label_source != 'ibm_original'), 0
                ) AS fraud_rate_excluding_ibm
            FROM transactions GROUP BY 1 ORDER BY 1
        """)
    write_table(db, tables, "geography_by_year", """
        SELECT txn_year, geography, count(*) AS transactions,
            count_if(label_source = 'legit') AS legit,
            count_if(label_source = 'ibm_original') AS ibm_original_fraud,
            count_if(label_source = 'added_fraud') AS added_fraud
        FROM transactions GROUP BY 1, 2 ORDER BY 1, 2
    """)
    write_table(db, tables, "scenario_by_year", """
        SELECT txn_year, scenario_id, scenario, origin, count(*) AS transactions,
            count_if(is_fraud = 1) AS fraud
        FROM transactions GROUP BY ALL ORDER BY 1, 2, 4
    """)
    columns = [row[0] for row in db.execute("DESCRIBE raw_transactions").fetchall()]
    missing_terms = []
    for column in columns:
        missing_terms.append(
            f"""count_if("{column}" IS NULL OR trim(CAST("{column}" AS VARCHAR)) = '')
                AS "{column}" """
        )
    counts = db.execute(f"SELECT {', '.join(missing_terms)} FROM raw_transactions").fetchone()
    total = db.execute("SELECT count(*) FROM raw_transactions").fetchone()[0]
    with (tables / "missingness.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["column", "null_or_blank", "fraction"])
        writer.writerows((name, count, count / total) for name, count in zip(columns, counts))


def write_distributions(db, tables):
    write_table(db, tables, "amount_summary", """
        SELECT label_source, count(amount) AS amounts, count_if(amount < 0) AS refunds,
            min(amount) AS minimum, avg(amount) AS mean, stddev_samp(amount) AS sd,
            approx_quantile(amount, [0.01, 0.25, 0.50, 0.75, 0.95, 0.99]) AS percentiles,
            max(amount) AS maximum
        FROM transactions GROUP BY 1 ORDER BY 1
    """)
    for entity in ('"user"', "card"):
        name = entity.strip('"')
        write_table(db, tables, f"{name}_history_lengths", f"""
            SELECT {entity} AS id, count(*) AS transactions, min(timestamp) AS first_transaction,
                max(timestamp) AS last_transaction
            FROM raw_transactions GROUP BY 1 ORDER BY 1
        """)
    for name, expression in {
        "merchant": "merchant_id",
        "merchant_category": "mcc",
        "transaction_hour": "hour(timestamp)",
        "transaction_method": "use_chip",
        "merchant_state": "merchant_state",
    }.items():
        write_table(db, tables, f"fraud_by_{name}", f"""
            SELECT {expression} AS category, count(*) AS transactions,
                count_if(label_source = 'legit') AS legit,
                count_if(label_source = 'ibm_original') AS ibm_original_fraud,
                count_if(label_source = 'added_fraud') AS added_fraud
            FROM transactions GROUP BY 1 ORDER BY transactions DESC, category
        """)


def ranking_metrics(score_groups):
    positives = sum(fraud for _, fraud, _ in score_groups)
    negatives = sum(legit for _, _, legit in score_groups)
    true_positives = false_positives = 0
    ap = auc = 0.0
    if not positives or not negatives:
        return positives, negatives, None, None
    for _, fraud, legit in score_groups:
        true_positives += fraud
        false_positives += legit
        ap += (fraud / positives) * (true_positives / (true_positives + false_positives))
        auc += (legit / negatives) * ((true_positives - fraud / 2) / positives)
    return positives, negatives, ap, auc


def write_shortcut_audit(db, tables):
    features = {
        "geography": "geography",
        "merchant": "CAST(merchant_id AS VARCHAR)",
        "merchant_category": "CAST(mcc AS VARCHAR)",
        "amount_bin": """CASE
            WHEN amount < 0 THEN 'refund' WHEN amount < 10 THEN '0-10'
            WHEN amount < 50 THEN '10-50' WHEN amount < 100 THEN '50-100'
            WHEN amount < 250 THEN '100-250' WHEN amount < 500 THEN '250-500'
            WHEN amount >= 500 THEN '500+' END""",
        "transaction_method": "use_chip",
    }
    with (tables / "shortcut_baselines.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["field", "cohort", "year", "positives", "negatives", "prevalence", "ap", "auroc"])
        for field, expression in features.items():
            for cohort, condition in (
                ("all_labels", "TRUE"),
                ("exclude_ibm_original", "label_source != 'ibm_original'"),
            ):
                groups = db.execute(f"""
                    WITH counts AS (
                        SELECT
                            CASE WHEN txn_year BETWEEN 2012 AND 2016 THEN 2016
                                 ELSE txn_year END AS period,
                            coalesce({expression}, '<missing>') AS category,
                            count_if(is_fraud = 1) AS fraud, count_if(is_fraud = 0) AS legit
                        FROM transactions
                        WHERE txn_year BETWEEN 2012 AND 2019 AND ({condition})
                        GROUP BY 1, 2
                    ), prior AS (
                        SELECT sum(fraud) / sum(fraud + legit) AS rate FROM counts WHERE period = 2016
                    ), fitted AS (
                        SELECT category, (fraud + 20 * rate) / (fraud + legit + 20) AS score
                        FROM counts CROSS JOIN prior WHERE period = 2016
                    )
                    SELECT period, coalesce(score, rate) AS prediction,
                        sum(fraud) AS fraud, sum(legit) AS legit
                    FROM counts LEFT JOIN fitted USING (category) CROSS JOIN prior
                    WHERE period >= 2017
                    GROUP BY 1, 2 ORDER BY period, prediction DESC
                """).fetchall()
                for year in YEARS:
                    ranked = [(score, fraud, legit) for period, score, fraud, legit in groups if period == year]
                    positives, negatives, ap, auc = ranking_metrics(ranked)
                    total = positives + negatives
                    writer.writerow([field, cohort, year, positives, negatives, positives / total if total else None, ap, auc])


def make_figures(db, figures):
    fig, axis = plt.subplots(figsize=(8, 4.3), layout="constrained")
    for source in ("ibm_original", "added_fraud"):
        data = db.execute("""
            SELECT txn_year, count_if(geography = 'foreign') / count(*) AS share
            FROM transactions WHERE label_source = ? AND txn_year BETWEEN 2012 AND 2019
            GROUP BY 1 ORDER BY 1
        """, [source]).fetchall()
        years, shares = zip(*data)
        axis.plot(years, [share * 100 for share in shares], marker="o", label=source.replace("_", " "))
    axis.axvline(2017.5, linestyle="--", color="0.55", linewidth=1)
    axis.set(xlabel="Transaction year", ylabel="Foreign transactions among fraud (%)")
    axis.legend(frameon=False)
    fig.savefig(figures / "fraud_geography_by_year.png", dpi=160)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(8, 4.3), layout="constrained")
    for source in ("legit", "ibm_original", "added_fraud"):
        data = db.execute("""
            SELECT floor(log10(amount) * 10) AS bucket, count(*) AS n
            FROM transactions WHERE label_source = ? AND amount > 0
            GROUP BY 1 ORDER BY 1
        """, [source]).fetchall()
        bins, counts = zip(*data)
        axis.plot([10 ** ((bucket + 0.5) / 10) for bucket in bins],
                  [count / sum(counts) for count in counts], label=source.replace("_", " "))
    axis.set(xscale="log", xlabel="Positive transaction amount (USD)", ylabel="Fraction per log-spaced bin")
    axis.legend(frameon=False)
    fig.savefig(figures / "amount_distribution.png", dpi=160)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--results", required=True, type=Path)
    args = parser.parse_args()
    tables = args.results / "tables"
    figures = args.results / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    paths, fingerprint = verify_release(args.data)
    config = {
        "threads": os.environ.get("SLURM_CPUS_PER_TASK", "2"),
        "memory_limit": "5GB",
    }
    with duckdb.connect(config=config) as db:
        prepare_views(db, paths)
        validate_data(db, fingerprint)
        print(f"Verified release {REVISION} against publisher counts and hashes", flush=True)
        write_overview(db, tables)
        write_distributions(db, tables)
        write_shortcut_audit(db, tables)
        make_figures(db, figures)
    print(f"Saved dataset audit to {args.results}", flush=True)


def final_audit(db, results):
    """Audit the final supervised cohort separately from the retained history."""
    tables = results / "tables" / "final_audit"
    figures = results / "figures" / "final_audit"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)

    for dimension in ("txn_year", "project_split"):
        write_table(db, tables, dimension, f"""
            SELECT {dimension}, count(*) AS observed_events, count(target) AS prediction_rows,
                count(target) FILTER (WHERE target = 0) AS negatives,
                count(target) FILTER (WHERE target = 1) AS frauds,
                avg(target) AS fraud_rate,
                count_if(target_policy = 'ibm_original_fraud') AS ibm_original_history,
                count_if(target_policy = 'blocked_card_attempt') AS blocked_attempt_history
            FROM event_stream GROUP BY 1 ORDER BY 1
        """)
    write_table(db, tables, "geography_by_year", """
        SELECT txn_year, geography, count(*) AS prediction_rows,
            count_if(target = 1) AS frauds, avg(target) AS fraud_rate
        FROM prediction_cohort GROUP BY 1, 2 ORDER BY 1, 2
    """)
    write_table(db, tables, "scenario_by_year", """
        SELECT txn_year, scenario, target_policy, count(*) AS observed_events,
            count(target) AS prediction_rows, count_if(target = 1) AS frauds
        FROM event_stream GROUP BY ALL ORDER BY 1, 2, 3
    """)
    fields = ("row_id", "user", "card_index", "card", "timestamp", "amount", "use_chip",
              "mcc", "merchant_id", "merchant_city", "merchant_state", "errors",
              "is_fraud", "scenario_id", "scenario", "origin", "split", "episode", "is_probe")
    null_terms = ", ".join(
        f"""count_if("{field}" IS NULL OR trim("{field}"::VARCHAR) = '') AS "{field}" """
        for field in fields
    )
    counts = db.execute(f"SELECT count(*), {null_terms} FROM prediction_cohort").fetchone()
    with (tables / "missingness.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["column", "null_or_blank", "fraction", "available_in_release"])
        writer.writerows((field, count, count / counts[0], True)
                         for field, count in zip(fields, counts[1:]))
        writer.writerow(["merchant_zip", counts[0], 1, False])

    write_table(db, tables, "amount_distribution", """
        SELECT project_split, target, count(*) AS prediction_rows, min(amount) AS min_amount,
            avg(amount) AS mean_amount, stddev_samp(amount) AS stddev_amount,
            approx_quantile(amount, [0.01, 0.25, 0.5, 0.75, 0.95, 0.99]) AS quantiles,
            max(amount) AS max_amount, count_if(amount < 0) AS refunds
        FROM prediction_cohort GROUP BY ALL ORDER BY 1, 2
    """)
    for field in ("merchant_id", "mcc", "use_chip"):
        write_table(db, tables, f"{field}_bias", f"""
            SELECT project_split, {field}, count(*) AS prediction_rows,
                count_if(target = 1) AS frauds, avg(target) AS fraud_rate
            FROM prediction_cohort GROUP BY ALL ORDER BY project_split, prediction_rows DESC, {field}
        """)
    _final_shortcuts(db, tables)
    fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
    for label in (0, 1):
        cells = db.execute("""
            SELECT floor(log10(amount) * 10), count(*)
            FROM prediction_cohort WHERE target = ? AND amount > 0 GROUP BY 1 ORDER BY 1
        """, [label]).fetchall()
        if cells:
            sizes, counts = zip(*cells)
            total = sum(counts)
            ax.plot([10 ** ((size + 0.5) / 10) for size in sizes],
                    [count / total for count in counts], label=("Fraud" if label else "Legitimate"))
    ax.set(xscale="log", xlabel="Positive transaction amount (USD)",
           ylabel="Fraction per log-spaced bin")
    ax.legend(frameon=False)
    fig.savefig(figures / "amount_distribution.png", dpi=160)
    plt.close(fig)


def _final_shortcuts(db, tables):
    from .features import mcc_group

    db.create_function("audit_group_mcc", mcc_group, ["INTEGER"], "INTEGER")
    db.execute("""
        CREATE TEMP TABLE audit_mcc_groups AS
        SELECT mcc, audit_group_mcc(mcc) AS grouped_mcc FROM (SELECT DISTINCT mcc FROM event_stream)
    """)
    db.execute("""
        CREATE TEMP VIEW audit_shortcut_rows AS
        SELECT * FROM prediction_cohort LEFT JOIN audit_mcc_groups USING (mcc)
    """)
    with (tables / "shortcut_baselines.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["field", "year", "positives", "negatives", "ap", "auroc"])
        for field in ("geography", "merchant_id", "mcc", "grouped_mcc", "use_chip"):
            rows = db.execute(f"""
                WITH counts AS (
                    SELECT CASE WHEN txn_year <= 2016 THEN 2016 ELSE txn_year END AS period,
                        {field} AS category, count_if(target = 1) AS fraud,
                        count_if(target = 0) AS legit
                    FROM audit_shortcut_rows GROUP BY 1, 2
                ), prior AS (
                    SELECT sum(fraud) / sum(fraud + legit) AS rate FROM counts WHERE period = 2016
                ), fitted AS (
                    SELECT category, (fraud + 20 * rate) / (fraud + legit + 20) AS score
                    FROM counts CROSS JOIN prior WHERE period = 2016
                )
                SELECT period, coalesce(score, rate) AS prediction, sum(fraud), sum(legit)
                FROM counts LEFT JOIN fitted USING (category) CROSS JOIN prior
                WHERE period >= 2017 GROUP BY 1, 2 ORDER BY period, prediction DESC
            """).fetchall()
            for year in YEARS:
                scores = [(score, fraud, legit) for period, score, fraud, legit in rows if period == year]
                writer.writerow([field, year, *ranking_metrics(scores)])


if __name__ == "__main__":
    main()
