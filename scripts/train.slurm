#!/bin/bash
#SBATCH --job-name=bankfraud-train
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=05:00:00
set -euo pipefail

repo_dir=$1
work_dir=$2
python_bin=$3
shift 3

export PYTHONPATH="$repo_dir"
export PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS="$SLURM_CPUS_PER_TASK"
export OMP_NUM_THREADS="$SLURM_CPUS_PER_TASK"
exec "$python_bin" -m src.train --config "$repo_dir/configs/benchmark.yaml" --work-dir "$work_dir" "$@"
