#!/bin/bash
#SBATCH --job-name=bankfraud-gpu
#SBATCH --partition=hpg-b200,hpg-rtx6000
#SBATCH --gres=gpu:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=06:00:00
set -euo pipefail

repo_dir=$1
work_dir=$2
python_bin=$3
mode=$4
shift 4

export PYTHONPATH="$repo_dir"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=2
export BANKFRAUD_DATALOADER_WORKERS=4

if [[ ! -x "$python_bin" ]]; then
    printf 'CUDA Python environment is missing at %s\n' "$python_bin" >&2
    exit 1
fi
srun --ntasks=1 "$python_bin" -c '
import torch

if not torch.cuda.is_available():
    raise SystemExit("No usable CUDA device")
x = torch.ones(32, 32, device="cuda")
assert (x @ x)[0, 0].item() == 32.0
print(f"CUDA verified: {torch.cuda.get_device_name(0)}; torch={torch.__version__}; CUDA={torch.version.cuda}")
'

config="$repo_dir/configs/benchmark.yaml"
case "$mode" in
    batch)
        status=0
        srun --ntasks=1 "$python_bin" -m src.benchmark --config "$config" \
            --work-dir "$work_dir" --device cuda "$@" || status=$?
        if [[ "$status" == 75 ]]; then
            exit 0
        fi
        if [[ "$status" == 0 || "$status" == 76 ]]; then
            pending=$(squeue -r -h -j "$SLURM_ARRAY_JOB_ID" -t PENDING -o '%i')
            if [[ -n "$pending" ]]; then
                mapfile -t unused <<< "$pending"
                scancel --state=PENDING "${unused[@]}"
            fi
        fi
        exit "$status"
        ;;
    pilot)
        models=(lstm toloka_transformer tabbert_mlp)
        model_index=$SLURM_ARRAY_TASK_ID
        exec srun --ntasks=1 "$python_bin" -m src.train --config "$config" \
            --work-dir "$work_dir" --device cuda --model "${models[$model_index]}" --fraction 0.01 "$@"
        ;;
    train|benchmark)
        array_args=()
        if [[ "$mode" == benchmark && -n ${SLURM_ARRAY_TASK_ID:-} ]]; then
            array_args=(--shards "$((SLURM_ARRAY_TASK_MAX + 1))" --shard-index "$SLURM_ARRAY_TASK_ID")
        fi
        exec srun --ntasks=1 "$python_bin" -m "src.$mode" --config "$config" \
            --work-dir "$work_dir" --device cuda "${array_args[@]}" "$@"
        ;;
    *)
        printf 'Unknown GPU job mode %s\n' "$mode" >&2
        exit 2
        ;;
esac
