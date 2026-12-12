"""Run the CardHistory-Fraud audit and model-ready data pipeline."""

import argparse
import os
from pathlib import Path

import duckdb

from .audit import final_audit, prepare_views, validate_data, verify_release
from .preprocess import register_cohort


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--stage", choices=("audit", "prepare", "all"), default="all")
    parser.add_argument("--memory", default="10GB")
    args = parser.parse_args()

    paths, fingerprint = verify_release(args.data)
    spill = args.work_dir / "data" / "processed" / "duckdb_temp"
    spill.mkdir(parents=True, exist_ok=True)
    settings = {"threads": os.environ.get("SLURM_CPUS_PER_TASK", "2"),
                "memory_limit": args.memory, "temp_directory": str(spill)}
    with duckdb.connect(config=settings) as db:
        prepare_views(db, paths)
        register_cohort(db)
        if args.stage in ("audit", "all"):
            validate_data(db, fingerprint)
            final_audit(db, args.work_dir / "results")
            print("Final cohort audit complete", flush=True)
        if args.stage in ("prepare", "all"):
            from .dataset import build_dataset

            build_dataset(db, args.work_dir / "data" / "processed" / "cardhistory")
            print("Model-ready dataset complete", flush=True)


if __name__ == "__main__":
    main()
