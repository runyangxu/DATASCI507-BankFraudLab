# BankFraudLab report materials

## Dataset and protocol

The pinned Toloka CardHistory-Fraud release contains **24,937,300** transactions and 105,740 source positives. The project retains **24,592,473** observable events from 1991–2019. The 344,827 transactions from 2020 are outside the event stream. The 1991–2011 period supplies historical warm-up. Original IBM fraud and blocked-card attempts in 2012–2019 remain observable events without supervised labels. The resulting supervised cohort has **13,824,741** examples and **22,615** frauds. Counts of transactions/frauds are 8,531,799/14,411 for training in 2012–2016, 1,767,237/2,464 for validation in 2017, 1,762,116/2,740 for the 2018 test, and 1,763,589/3,000 for the 2019 test. Validation and test fraud rates are 0.13943%, 0.15549%, and 0.17011%, respectively. Merchant state is missing for 12.60% of supervised rows. Merchant ZIP is absent from the source release. [Dataset details](data/DATA.md)

Evaluation runs separately by year. Validation AP in 2017 selects checkpoints and representative configurations. The 2017 maximum-F1 and 99th/99.9th score percentile thresholds are held fixed on the test years. Independent top-k review budgets rank by descending score and break ties using row ID. All models share splits, strictly earlier observable history, and training-only encoders. The label-efficiency subsets are stratified and nested. TabBERT pretraining keeps its budget fixed at 250,000 unlabeled training-period events. [Protocol](experiments/PROTOCOL.md)

## Benchmark findings

The export covers **110 unique runs**, **140 task memberships**, and **330 run-year metric records**. Each model's default configuration is shared across T1–T4. The table reports mean paired AP changes within each model, with the ten models weighted equally. A change of 0.01 equals one AP percentage point.

| Comparison | Mean ΔAP 2017 | Mean ΔAP 2018 | Mean ΔAP 2019 |
|---|---:|---:|---:|
| T1 Same-card vs. current | +0.14769 | +0.13754 | +0.12067 |
| T1 Other-card vs. current | +0.04146 | +0.04250 | +0.03855 |
| T1 All-user vs. current | +0.12266 | +0.11532 | +0.10570 |
| T2 Full vs. Strict | −0.00695 | −0.00980 | +0.00767 |
| T3 L=128 vs. L=10 | +0.03847 | +0.03494 | +0.04100 |
| T4 50% vs. 1% labels | +0.21920 | +0.22249 | +0.22400 |
| T4 100% vs. 1% labels | +0.22841 | +0.23191 | +0.23358 |

Same-card and all-user history improved AP over current inputs for all ten models in each year. Other-card history improved AP for 9/10, 10/10, and 8/10 models. Full improved AP for 5/10 models in 2018 and 6/10 in 2019. At the fixed all-user/Strict settings in T3, 128 prior transactions outperformed 10 for all ten models in both tests. Full labels improved on 1% for all ten models in both test years. The mean gain from 50% to full labels was about 0.009–0.010 AP. [Task results](experiments/all_tasks.csv) · [Run-year metrics](experiments/metrics.csv)

Each row below uses the model family's highest-2017-AP configuration.

| Model | 2017 AP | 2018 AP | 2019 AP |
|---|---:|---:|---:|
| Toloka Transformer | 0.64883 | 0.69102 | 0.66043 |
| LSTM | 0.62089 | 0.66118 | 0.60769 |
| TabBERT + Transformer | 0.61514 | 0.65960 | 0.60501 |
| TabBERT + LSTM | 0.59531 | 0.63775 | 0.58270 |
| XGBoost | 0.57578 | 0.61780 | 0.56990 |
| MLP | 0.56063 | 0.60835 | 0.55110 |
| TabM | 0.55899 | 0.60409 | 0.56771 |
| TabBERT + MLP | 0.41621 | 0.47938 | 0.45902 |
| TabBERT + TabM | 0.40879 | 0.47381 | 0.45497 |
| Logistic Regression | 0.33354 | 0.40552 | 0.36312 |

The highest-validation-AP bundle is **Toloka Transformer with all-user history, Strict features, L=128, and all labels**. It has 124,209 trainable parameters. Its 2018/2019 AP is **0.69102/0.66043**, and ROC AUC is **0.97983/0.98563**. At 1% review, recall is **79.34%/80.70%** and precision is **12.34%/13.73%**. At 0.1% review, recall is **58.32%/52.23%** and precision is **90.69%/88.88%**. The fixed review threshold from 2017 flags about 1.019%/1.020% in 2018/2019. [Selected model configurations](curves/selected_by_2017_ap.csv) · [Budget metrics](curves/review_budget.csv)

## Synthetic artifacts and errors

Final single-field AP for 2018/2019 is **0.23190/0.19531** for merchant ID, **0.17322/0.14441** for raw MCC, **0.16616/0.12142** for grouped MCC, and **0.00527/0.00624** for geography. The final test cohorts include 29,405 and 30,349 offline foreign transactions, with zero supervised fraud. Online fraud prevalence exceeds domestic prevalence. Strict grouped MCC, payment method, and relative merchant behavior can still depend on the synthetic generation process. [Audit details](audit/AUDIT.md)

At 1% review, the default model reviewed 17,621 transactions in 2018 and 17,635 in 2019. The 2018 counts were 2,174 TP, 15,447 FP, and 566 FN. The 2019 counts were 2,421 TP, 15,214 FP, and 579 FN. Median TP amounts were 3.545/10.86, and median FN amounts were 40.075/35.47. Grouped MCC 54 had the most FNs in both years, 131/134. The merchant was absent from the capped history for 67.30%/65.63% of TPs and 43.46%/47.67% of FNs. Amount, grouped_mcc, and clock_cos ranked highest in the selected model's saved validation perturbation analysis of current fields. These results describe associations and score sensitivity. [Error analysis](interpretation/INTERPRETATION.md)

## Artifact index

| Material | Contents |
|---|---|
| [Data](data/DATA.md) | Annual and split counts before and after filtering, amount quantiles and histograms, and missingness |
| [Audit](audit/AUDIT.md) | Geography, merchant ID, raw and grouped MCC, and single-field baselines |
| [Input contract](configs/FEATURES.md) | Strict and Full formulas, types, dimensions, history scopes, and per-run YAML |
| [Experiments](experiments/PROTOCOL.md) | T1–T4 designs, shared configurations, metrics, and training time |
| [Curves](curves/CURVES.md) | PR and ROC points and exact review-budget confusion counts |
| [Models](experiments/MODELS.md) | Ten architectures, sizes, hyperparameters, and frozen TabBERT encoding |
| [Interpretation](interpretation/INTERPRETATION.md) | Amounts, time, merchant, history, feature importance, FP, and FN |
| [Django system](system/SYSTEM.md) | Schema, APIs, inference, 18 app checks, and six actual screenshots |
| [Environment](environment/REPRODUCTION.md) | Repository inventory, source hashes, Slurm allocations, software, commands, and citations |

## Limitations

- The benchmark uses one synthetic release and one seed. Repeated-seed estimates, confidence intervals, and external validation on real transactions are outside the saved results.
- History excludes equal timestamps and truncates each selected scope. Strict and Full can still exploit synthetic MCC or behavioral patterns. Sequence and tabular models see different representations of some historical attributes.
- T4 reduces downstream labeled samples while preserving observable history and the fixed TabBERT pretraining budget. TabBERT comparisons also vary downstream heads and use a frozen encoder. Test-set maxima are descriptive.
- Feature importance uses gain, coefficient magnitude, or small-sample score perturbation, depending on family. Error examples come from one model and a defined budget. Hardware, preprocessing, validation, and caching affect timing comparisons.
- PR and ROC coordinates are sampled from the saved scores. Formal areas use the stored metrics. Review-budget points are complete. Django testing covers the local demo and real model scoring. Production throughput, customer-level authorization, and external payment integration were not tested.
