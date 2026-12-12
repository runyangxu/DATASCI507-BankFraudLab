#!/bin/bash
#SBATCH --job-name=bankfraud-benchmark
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
args=()
if [[ -n ${SLURM_ARRAY_TASK_ID:-} ]]; then
    args=(--shards "$((SLURM_ARRAY_TASK_MAX + 1))" --shard-index "$SLURM_ARRAY_TASK_ID")
fi
exec "$python_bin" -m src.benchmark --config "$repo_dir/configs/benchmark.yaml" \
    --work-dir "$work_dir" "${args[@]}" "$@"
