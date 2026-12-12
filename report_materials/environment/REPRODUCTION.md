# Environment, commands, and references

## Recorded environment

- The source inventory and SHA-256 hashes record the project layout at the time the results were assembled. The original snapshot predates the GitHub upload and the English documentation update. Run configuration and device details come from the saved bundles and logs. [Project inventory](PROJECT_TREE.md) · [Source checksums](source_sha256.csv)
- The job map associates all 110 configurations with their Slurm logs. Of 23 CPU runs, 22 used Logistic Regression or XGBoost and one was an early MLP run. Of 87 GPU runs, 51 used NVIDIA B200 and 36 used NVIDIA RTX PRO 6000 Blackwell Server Edition. Continuous batch jobs 54558963_0 and 54558963_1 used B200 and RTX PRO 6000, respectively. Each requested one GPU, eight CPU cores, and 32 GB of host memory. Cancelled array entries represent scheduling changes, and all 110 final configurations have results. [Run-to-job map](run_job_map.csv) · [Slurm accounting](slurm_jobs.csv)
- RHEL 9 compute nodes list AMD Milan, AMD Rome, AMD Turin, and Intel Emerald features. The node inventory records host specifications, while individual job rows record allocation. Peak GPU memory measures PyTorch allocations. The installed driver version was not captured for every run. [Node inventory](slurm_nodes.csv)
- The environment used Python 3.13.7. GPU launch logs record PyTorch 2.9.1+cu128 with CUDA runtime 12.8. The CPU analysis and demo environment uses PyTorch 2.9.1+cpu, DuckDB 1.4.4, NumPy 2.5.5, PyArrow 22.0.0, scikit-learn 1.8.0, XGBoost CPU 3.1.3, Django 5.2.8, and DRF 3.16.1. [Other package versions](software_demo_and_analysis.csv)
- Slurm elapsed time includes startup, inference, and other job activity. The training time field is measured inside each bundle. Both retain the original hardware and cache conditions.

## Commands

These commands document the original workflow. The Home and Blue paths below refer to the recorded HiPerGator setup. For portable commands and the bundled Django demo, use the [repository README](https://github.com/runyangxu/DATASCI507-BankFraudLab#readme).

```bash
repo_dir=/home/rx23.fsu/BankFraudLab
work_dir=/blue/yd24f.fsu/rx23.fsu/BankFraudLab
cd "$repo_dir"
export PYTHONPATH="$repo_dir"
cpu="$repo_dir/.venv-stage1/bin/python"
gpu="$repo_dir/.venv-gpu/bin/python"

# Download the pinned release, then audit and prepare it
"$cpu" -m src.data.download --output "$work_dir/data/raw/cardhistory_fraud"
"$cpu" -m src.data.pipeline --data "$work_dir/data/raw/cardhistory_fraud" --work-dir "$work_dir" --stage all

# Inspect the saved logs and actual Slurm allocations
sacct -X -j 54392039,54392221,54454865,54533792,54533813,54558963,54533793
rg 'CUDA verified|^Starting |2019: AP=' "$work_dir/logs"

# CPU job array for all 11 XGBoost configurations
sbatch --array=0-10%1 --chdir="$work_dir" --output="$work_dir/logs/repro-cpu-%A_%a.log" \
  scripts/benchmark.slurm "$repo_dir" "$work_dir" "$cpu" --model xgboost

# Continuous allocation, one GPU at a time
sbatch --array=0-3%1 --time=12:00:00 --account=yd24f.fsu --qos=yd24f.fsu \
  --chdir="$work_dir" --output="$work_dir/logs/repro-gpu-%A_%a.log" \
  scripts/train_gpu.slurm "$repo_dir" "$work_dir" "$gpu" batch \
  --config "$repo_dir/configs/benchmark.yaml" --batch-minutes 710 \
  --failures-file "$work_dir/logs/repro-gpu-failures.json"

# Export tables and plots from saved predictions
"$cpu" -m src.interpret --config configs/benchmark.yaml --work-dir "$work_dir"

# Use a separate Django database with saved models
export BANKFRAUD_WORK_DIR="$work_dir"
export BANKFRAUD_DATABASE=/tmp/bankfraud-demo.sqlite3
"$cpu" banking_system/manage.py migrate
"$cpu" banking_system/manage.py check
"$cpu" banking_system/manage.py createsuperuser
BANKFRAUD_DEBUG=1 "$cpu" banking_system/manage.py runserver 127.0.0.1:8000
```

## References used by the implementation

- Toloka CardHistory-Fraud, the source dataset and benchmark implementation. [Dataset card](https://huggingface.co/datasets/toloka/CardHistory-Fraud) · [Source repository](https://github.com/Toloka/CardHistory-Fraud)
- Mašková and Šmídl, *A Standardized Training and Evaluation Protocol for Sequential Fraud Detection*, ICAIF 2026, a reference for temporal evaluation and grouped MCC. [Paper DOI](https://doi.org/10.1145/3858063.3858860) · [Benchmark repository](https://github.com/masenka31/fraud-benchmark) · [IBM CCF feature script](https://github.com/masenka31/fraud-benchmark/blob/master/src/fraud_benchmark/experiments/features/ibm_ccf.py)
- Padhi et al., *Tabular Transformers for Modeling Multivariate Time Series*, ICASSP 2021, the TabBERT reference. [Paper](https://arxiv.org/abs/2011.01843) · [TabFormer code](https://github.com/IBM/TabFormer)
- Gorishniy, Kotelnikov, and Babenko, *TabM: Advancing Tabular Deep Learning with Parameter-Efficient Ensembling*, ICLR 2025. [Paper](https://arxiv.org/abs/2410.24210)
