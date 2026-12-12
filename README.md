# BankFraudLab

BankFraudLab is a STATS 507 course project that measures whether transaction history improves fraud detection under temporal shift. It uses Toloka's public synthetic CardHistory-Fraud and serves trained bundles through a Django risk-management demo.

**[IEEE paper](BankFraudLabPaper/BankFraudLab.pdf)** · **[Project workflow](#project-workflow)** · **[Quick start](#quick-start)** · **[Dataset](#cohort-and-features)** · **[Experiments](#train-and-evaluate)** · **[Django operation](#run-the-django-demo)** · **[Python entry points](#python-entry-points)**

## Project workflow

![The original BankFraudLab pipeline figure from the IEEE paper](BankFraudLabPaper/BankFraudLab_Pipeline.png)

[Original vector figure from the paper](BankFraudLabPaper/BankFraudLab_Pipeline.pdf)

1. Download the pinned CardHistory-Fraud release and verify the publisher checksums.
2. Audit synthetic artifacts, filter supervised labels, and create the chronological train, validation, and test splits.
3. Build the shared transaction feature store and causal history indexes for tabular, sequence, and TabBERT inputs.
4. Train and evaluate 110 distinct configurations across four benchmark tasks. Use 2017 validation AP to select configurations, then report 2018 and 2019 independently.
5. Load the selected bundle into Django to score transactions, apply review and hold thresholds, and save decisions in SQLite.

## View the project on GitHub

The Django demo scores card transactions, shows customer history across cards, and lets an administrator change the model and risk thresholds. The screenshots below show the running app. See the [screen-by-screen walkthrough](report_materials/system/SYSTEM.md) for the rest of the interface and the tested API behavior.

| Transaction decision | Benchmark dashboard |
| --- | --- |
| ![Django transaction decision with risk score and selected model](report_materials/system/screenshots/03-decision.png) | ![Django model performance table](report_materials/system/screenshots/05-performance.png) |

- The [results summary](report_materials/SUMMARY.md) links to all 110 runs, curve coordinates, and the artifact audit.
- The [portable Django demo](bankfraudlab_demo_assets.zip) includes the two trained models, a synthetic demo fixture, and local startup instructions. Extract it at the repository root and follow the included `DEMO.md`.
- The [report materials archive](report_materials.zip) contains the exported CSVs, configurations, system checks, and screenshots.

The published dataset and its pinned revision are documented in [the data notes](report_materials/data/DATA.md). Use the downloader below to reproduce the full experiments. The small Django demo uses its bundled fixture and weights.

## Quick start

Use Python 3.13. Run these commands in Bash from a fresh checkout.

```bash
git clone https://github.com/runyangxu/DATASCI507-BankFraudLab.git
cd DATASCI507-BankFraudLab
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-web.txt
```

To score a transaction with the released weights, continue to [Run the Django demo](#run-the-django-demo). To reproduce the benchmark, start with [the data pipeline](#reproduce-the-data-pipeline).

## Reproduce the data pipeline

On HiPerGator, keep the code checkout in Home and use the Blue project directory for data, models, logs, and experiment outputs. On another machine, the checkout and work directory can be the same. Use Python 3.13. For HiPerGator, the Conda module can supply Python.

    repo_dir="$PWD"
    work_dir="/blue/YOUR_GROUP/YOUR_USER/BankFraudLab"
    python -m venv .venv
    .venv/bin/python -m pip install -r requirements-web.txt

For a fresh checkout without the dataset, run the pinned downloader once. The current HiPerGator work directory already contains this release.

    .venv/bin/python -m src.data.download --output "$work_dir/data/raw/cardhistory_fraud"

Submit the full audit and data preparation for HiPerGator.

    mkdir -p "$work_dir/logs"
    sbatch --chdir="$work_dir" --output="$work_dir/logs/pipeline-%j.log" \
      scripts/data_pipeline.slurm "$repo_dir" "$work_dir" "$repo_dir/.venv/bin/python" all

For local development, set `work_dir="$PWD"` and run the same pipeline directly.

    .venv/bin/python -m src.data.pipeline \
      --data "$work_dir/data/raw/cardhistory_fraud" --work-dir "$work_dir" --stage all

Use `--stage audit` to regenerate only the final audit, or `--stage prepare` to build the shared model-ready data. The earlier artifact audit is available through `scripts/audit_data.py`.

## Cohort and features

| Role | Transaction years | Supervised transactions | Fraud |
| --- | --- | ---: | ---: |
| Historical warm-up | 1991–2011 | 0 | 0 |
| Training | 2012–2016 | 8,531,799 | 14,411 |
| Validation | 2017 | 1,767,237 | 2,464 |
| Test 1 | 2018 | 1,762,116 | 2,740 |
| Test 2 | 2019 | 1,763,589 | 3,000 |

The pinned release contains 24,937,300 raw transactions. The feature store contains 24,592,473 observable events through 2019. Exclude IBM original fraud and attempts on already blocked cards from all supervised splits. The underlying historical events remain available as transactions without labels. A decline marker may be counted for an earlier event only. Preserve the natural prevalence and geographic distribution in validation and both test years.

Strict Behavioral uses the transaction amount, amount shape, clock features, payment method, ICAIF grouped MCC, and relative historical behavior. Full adds raw MCC, merchant identity, city and state, and relative location history. The pinned release has no merchant ZIP field. Both settings use entity IDs only for history retrieval and exclude the current decline code, geography flags, scenario metadata, transaction year and prior fraud labels from the model input. Geography remains in the audit. In the final cohort, grouped MCC alone achieves AP 0.1662 for 2018 and 0.1214 for 2019, so retain the single-field artifact audit when interpreting a strong Strict Behavioral result.

All histories use timestamps strictly earlier than the current transaction. The same user can have multiple cards. Other-card history excludes the current card. A capped history computes all statistics and sequences from the same most recent events in that scope. Merchant novelty is relative to the available capped history. The feature store holds the underlying arrays and card and user indexes once. Tabular, sequence and TabBERT tokenization are generated from that store.

Vocabulary entries are fitted on eligible 2012–2016 training rows. Numeric scaler and token quantiles use a fixed row-ID hash sample of those rows. The store preserves disjoint padding and unknown tokens. TabBERT pretraining uses unlabeled events from 2012–2016 only, and both the pretraining budget and information settings are written to the checkpoint metadata.

## Train and evaluate

The classical baselines use the CPU. For neural models, install a PyTorch 2.9.1 build for the selected device and pass `--device cpu` or `--device cuda`. For CPU development, use the PyTorch CPU wheel.

    .venv/bin/python -m pip install torch==2.9.1+cpu \
      --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple

Train one model configuration.

    .venv/bin/python -m src.train --config configs/benchmark.yaml \
      --work-dir "$work_dir" --model xgboost --scope current

The benchmark YAML specifies ten models and four tasks. T1 varies the history scope. T2 compares Strict Behavioral and Full. T3 changes the history cap for both aggregations and sequences. T4 uses nested class-stratified subsets of labeled training rows. The TabBERT pretraining budget stays fixed across T4 downstream fractions and is recorded separately. The four tasks expand to 110 distinct configurations with the default YAML, and completed runs are reused.

    .venv/bin/python -m src.benchmark --config configs/benchmark.yaml \
      --work-dir "$work_dir" --plan-only

    sbatch --chdir="$work_dir" --output="$work_dir/logs/t1-%A_%a.log" --array=0-3%1 \
      scripts/benchmark.slurm "$repo_dir" "$work_dir" "$repo_dir/.venv/bin/python" \
      --task T1 --model xgboost

For GPU experiments, create a separate environment with the CUDA build of PyTorch and submit the job array. Each task requests one GPU on either the B200 or the 96 GB RTX PRO 6000 partition, along with eight CPU cores and 32 GB of host memory. It verifies CUDA with a small tensor operation before starting. This first array runs LSTM, Toloka Transformer and TabBERT+MLP with 1% of the labeled training data and the original validation and test sets, with at most two independent tasks running at once.

    python -m venv .venv-gpu
    .venv-gpu/bin/python -m pip install -r requirements-train.txt
    .venv-gpu/bin/python -m pip install torch==2.9.1+cu128 \
      --index-url https://download.pytorch.org/whl/cu128 --extra-index-url https://pypi.org/simple
    sbatch --array=0-2%2 --account=YOUR_GROUP --qos=YOUR_GROUP --chdir="$work_dir" \
      --output="$work_dir/logs/gpu-pilot-%A_%a.log" scripts/train_gpu.slurm \
      "$repo_dir" "$work_dir" "$repo_dir/.venv-gpu/bin/python" pilot

The same script accepts `train --model MODEL` for an individual experiment and `benchmark --task T4` for a set of neural configurations. Use `--partition=hpg-b200` to request a B200 exclusively. TabM and the Toloka Transformer use the shared input contract.

To keep one GPU across multiple experiments, use the `batch` mode with a single concurrent allocation. This example allows up to four 12-hour allocations and uses the same saved configuration across them.

    cp configs/benchmark.yaml "$work_dir/logs/continuous-config.yaml"
    sbatch --array=0-3%1 --time=12:00:00 --account=YOUR_GROUP --qos=YOUR_GROUP \
      --chdir="$work_dir" --output="$work_dir/logs/gpu-continuous-%A_%a.log" \
      scripts/train_gpu.slurm "$repo_dir" "$work_dir" "$repo_dir/.venv-gpu/bin/python" batch \
      --config "$work_dir/logs/continuous-config.yaml" --batch-minutes 710 \
      --failures-file "$work_dir/logs/gpu-continuous-failures.json"

Each allocation skips completed bundles. It records a failed experiment and continues, and it defers work near the allocation deadline. Configurations that fail twice remain in the failure ledger for diagnosis. After the plan is complete, the running allocation cancels any unused pending slots in its own array.

Validation AP on 2017 selects parameters and model checkpoints. The F1 threshold and the initial review and hold thresholds are also chosen on 2017. The 2018 and 2019 results are computed separately. Top 1% means the highest scores at an exact review budget, with row ID breaking ties. The evaluation also reports the alert rates from fixed validation thresholds.

    .venv/bin/python -m src.tune --config configs/benchmark.yaml \
      --work-dir "$work_dir" --model xgboost

Validation-only tuning writes a ranked candidate table without evaluating the tests. Use the selected hyperparameters in the YAML for the benchmark run. Each bundle contains the model, encoders, feature names, configuration, metrics, and thresholds. Prediction Parquet files live under `results/predictions/`. After training, run the report command on a compute node to generate tables, curves, feature importance and high-risk transaction summaries.

    .venv/bin/python -m src.interpret --config configs/benchmark.yaml --work-dir "$work_dir"

## Run the Django demo

### Public demo container

The hosted demo runs the trained CPU model and starts with a synthetic customer and two cards.
Visitors can score example transactions, browse the synthetic history, and view the T1–T4 benchmark results.
The hosted demo previews scores without retaining submitted transactions. The sign-in, REST API, and risk administration are available in the local mode below.

Run the same container locally from the repository root:

```bash
docker build -t bankfraudlab-demo .
docker run --rm -p 127.0.0.1:7860:7860 bankfraudlab-demo
```

Open [the container demo](http://127.0.0.1:7860/). The container prepares a fresh demo database on startup.

### Launch locally with the saved models

With the [Quick start](#quick-start) environment active, run these commands from the repository root. The CPU PyTorch wheel command below is for Linux or WSL.

```bash
python -m pip install torch==2.9.1+cpu \
  --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple
python -m zipfile -e bankfraudlab_demo_assets.zip .
export BANKFRAUD_WORK_DIR="$PWD/bankfraudlab_demo_assets"
export BANKFRAUD_DATABASE="$BANKFRAUD_WORK_DIR/demo.sqlite3"
python banking_system/manage.py migrate
python banking_system/manage.py loaddata "$BANKFRAUD_WORK_DIR/demo_fixture.json"
python banking_system/manage.py createsuperuser
BANKFRAUD_DEBUG=1 python banking_system/manage.py runserver 127.0.0.1:8000
```

Open [the local app](http://127.0.0.1:8000/) and sign in with the superuser you created. The demo archive contains the validation-selected Transformer, an XGBoost baseline, the benchmark table, and a synthetic customer with two cards. To use the original HiPerGator artifacts instead, set BANKFRAUD_WORK_DIR to the project directory on Blue and choose a separate writable SQLite path with BANKFRAUD_DATABASE.

### Operate the demo

1. Open **Customer History**, then choose **Demo Customer** to view the transaction history across both cards.
2. Open **Transaction**, enter the sample below, and submit. The result shows the score, selected model, and Approve, Review, or Hold decision. The saved score and decision also appear in the customer's history.
3. Open **Risk Administration**, choose **Risk policies** in Django Admin, and select a model bundle. Enter both thresholds or leave both blank to use the bundle defaults. The review threshold must not exceed the hold threshold. To demonstrate an override, set both to zero and submit the same example with a new reference. The result will be Hold. Restore the defaults after the demo by clearing both thresholds.
4. Open **Model Performance** for the T1–T4 benchmark results. The transaction API supports GET and POST at `/api/transactions/`. Customer history is available at `/api/customers/<pk>/`. The UI and API require sign-in. [System architecture and API contract](report_materials/system/SYSTEM.md)

| Transaction field | Example value |
| --- | --- |
| Reference | DEMO-1001 (use a new reference each time) |
| Card | DEMO-CARD-A |
| Timestamp | 2019-06-10 10:15 |
| Amount | 41.00 |
| Payment method | Chip |
| MCC | 5411 |
| Merchant ID | 12345 |
| Merchant city | Gainesville |
| Merchant state | FL |

## Python entry points

| Entry point | Purpose |
| --- | --- |
| `python -m src.data.download` | Download and verify the pinned dataset. |
| `python -m src.data.pipeline` | Run the final audit and build the feature store and history indexes. |
| `python -m src.pretrain` | Train a TabBERT encoder for one feature and history setting. |
| `python -m src.train` | Train and evaluate one configuration and write its model bundle. |
| `python -m src.benchmark` | List or run configurations across T1–T4. |
| `python -m src.tune` | Search a model's parameter grid using validation AP. |
| `python -m src.interpret` | Export benchmark summaries from saved predictions. |
| `python banking_system/manage.py` | Migrate the database, load the fixture, perform system checks, or start Django. |

## Sources

- [Toloka CardHistory-Fraud data](https://huggingface.co/datasets/toloka/CardHistory-Fraud) and [benchmark code](https://github.com/Toloka/CardHistory-Fraud)
- [ICAIF 2026 sequential fraud protocol](https://doi.org/10.1145/3858063.3858860) and [IBM CCF feature implementation](https://github.com/masenka31/fraud-benchmark/blob/master/src/fraud_benchmark/experiments/features/ibm_ccf.py)
- [TabFormer and TabBERT](https://arxiv.org/abs/2011.01843)
- [TabM](https://arxiv.org/abs/2410.24210)
