# BankFraudLab

BankFraudLab is a STATS 507 course project that measures whether transaction history improves fraud detection under temporal shift. It uses Toloka's public synthetic CardHistory-Fraud and serves trained bundles through a Django risk-management demo.

## View the project on GitHub

The Django demo scores card transactions, shows customer history across cards, and lets an administrator change the model and risk thresholds. The screenshots below show the running app. See the [screen-by-screen walkthrough](report_materials/system/SYSTEM.md) for the rest of the interface and the tested API behavior.

| Transaction decision | Benchmark dashboard |
| --- | --- |
| ![Django transaction decision with risk score and selected model](report_materials/system/screenshots/03-decision.png) | ![Django model performance table](report_materials/system/screenshots/05-performance.png) |

- The [results summary](report_materials/SUMMARY.md) links to all 110 runs, curve coordinates, and the artifact audit.
- The [portable Django demo](bankfraudlab_demo_assets.zip) includes the two trained models, a synthetic demo fixture, and local startup instructions. Extract it at the repository root and follow the included `DEMO.md`.
- The [report materials archive](report_materials.zip) contains the exported CSVs, configurations, system checks, and screenshots.

The published dataset and its pinned revision are documented in [the data notes](report_materials/data/DATA.md). Use the downloader below to reproduce the full experiments. The small Django demo uses its bundled fixture and weights.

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

    export BANKFRAUD_WORK_DIR="$work_dir"
    .venv/bin/python banking_system/manage.py migrate
    .venv/bin/python banking_system/manage.py createsuperuser
    .venv/bin/python banking_system/manage.py runserver 127.0.0.1:8000

Sign in and use Django Admin to create a demo customer and one or more card references. The Transaction page and `POST /api/transactions/` score and persist a transaction. Customer history includes all the customer's cards. The Model Performance page reads benchmark results. In Risk Administration, select a model bundle and optional score thresholds. The default bundle is selected by 2017 AP. Each saved risk record includes the model ID and thresholds in effect for that decision.

## Sources

- [Toloka CardHistory-Fraud data](https://huggingface.co/datasets/toloka/CardHistory-Fraud) and [benchmark code](https://github.com/Toloka/CardHistory-Fraud)
- [ICAIF 2026 sequential fraud protocol](https://doi.org/10.1145/3858063.3858860) and [IBM CCF feature implementation](https://github.com/masenka31/fraud-benchmark/blob/master/src/fraud_benchmark/experiments/features/ibm_ccf.py)
- [TabFormer and TabBERT](https://arxiv.org/abs/2011.01843)
- [TabM](https://arxiv.org/abs/2410.24210)
