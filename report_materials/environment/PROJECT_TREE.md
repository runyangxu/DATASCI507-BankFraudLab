# Project file inventory

Complete authored-file inventory for the inspected Home checkout, excluding Git internals, local dependency environments, Python cache and generated report materials. The empty local `banking.sqlite3` is outside the source checksum list. Blue holds the original datasets and outputs.

```text
./.gitignore
./README.md
./banking_system/config/__init__.py
./banking_system/config/settings.py
./banking_system/config/urls.py
./banking_system/manage.py
./banking_system/transactions/__init__.py
./banking_system/transactions/admin.py
./banking_system/transactions/migrations/0001_initial.py
./banking_system/transactions/migrations/0002_transaction_decline_observed_at.py
./banking_system/transactions/migrations/__init__.py
./banking_system/transactions/models.py
./banking_system/transactions/serializers.py
./banking_system/transactions/services.py
./banking_system/transactions/templates/registration/login.html
./banking_system/transactions/templates/transactions/base.html
./banking_system/transactions/templates/transactions/customers.html
./banking_system/transactions/templates/transactions/detail.html
./banking_system/transactions/templates/transactions/performance.html
./banking_system/transactions/templates/transactions/transaction.html
./banking_system/transactions/urls.py
./banking_system/transactions/views.py
./configs/benchmark.yaml
./requirements-train.txt
./requirements-web.txt
./requirements.txt
./scripts/audit.slurm
./scripts/audit_data.py
./scripts/benchmark.slurm
./scripts/data_pipeline.slurm
./scripts/download_data.py
./scripts/report.slurm
./scripts/train.slurm
./scripts/train_gpu.slurm
./src/__init__.py
./src/architectures/__init__.py
./src/architectures/data.py
./src/architectures/logistic.py
./src/architectures/neural.py
./src/architectures/xgboost.py
./src/benchmark.py
./src/data/__init__.py
./src/data/audit.py
./src/data/dataset.py
./src/data/download.py
./src/data/features.py
./src/data/history.py
./src/data/pipeline.py
./src/data/preprocess.py
./src/decision.py
./src/encode.py
./src/evaluate.py
./src/inference.py
./src/interpret.py
./src/pretrain.py
./src/registry.py
./src/train.py
./src/tune.py
```

## Runtime artifact layout on Blue

```text
data/raw/cardhistory_fraud/{data/part-*.parquet, episodes.parquet, reissues.parquet, manifests}
data/processed/cardhistory/{manifest.json, encoders.json, *.npy}
models/<experiment-id>/{bundle.json, metrics.json, encoders.json, importance.json, model.pt|model.ubj|model.joblib}
models/pretrained/tabbert-*.pt
results/predictions/<experiment-id>/{2017,2018,2019}.parquet
results/tables/{final_audit,benchmark}/
results/figures/{final_audit,benchmark}/
logs/
```
