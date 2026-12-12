#!/bin/bash
#SBATCH --job-name=bankfraud-audit
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --time=00:30:00
set -euo pipefail

repo_dir=$1
data_dir=$2
results_dir=$3
python_bin=$4

exec "$python_bin" "$repo_dir/scripts/audit_data.py" --data "$data_dir" --results "$results_dir"
