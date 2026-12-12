#!/bin/bash
#SBATCH --job-name=bankfraud-report
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
set -euo pipefail

repo_dir=$1
work_dir=$2
python_bin=$3

export PYTHONPATH="$repo_dir"
export PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS="$SLURM_CPUS_PER_TASK"
export OMP_NUM_THREADS="$SLURM_CPUS_PER_TASK"
exec "$python_bin" -m src.interpret --config "$repo_dir/configs/benchmark.yaml" --work-dir "$work_dir"
