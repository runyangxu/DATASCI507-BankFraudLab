#!/bin/bash
#SBATCH --job-name=bankfraud-data
#SBATCH --cpus-per-task=4
#SBATCH --mem=20G
#SBATCH --time=02:00:00
set -euo pipefail

repo_dir=$1
work_dir=$2
python_bin=$3
stage=$4

export PYTHONPATH="$repo_dir"
export PYTHONDONTWRITEBYTECODE=1
exec "$python_bin" -m src.data.pipeline \
    --data "$work_dir/data/raw/cardhistory_fraud" --work-dir "$work_dir" \
    --stage "$stage" --memory 7GB
