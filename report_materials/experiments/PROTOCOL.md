# Experimental protocol and result tables

| Task | Varied factor | Fixed settings | Model × condition |
|---|---|---|---:|
| T1 | Current, same card, other cards, all user cards | Strict, L=32, 100% training | 40 |
| T2 | Strict, Full | All user cards, L=32, 100% training | 20 |
| T3 | L=10, 32, 64, 128 | All user cards, Strict, 100% training | 40 |
| T4 | 1%, 10%, 50%, 100% labeled training data | All user cards, Strict, L=32 | 40 |

Each task includes all ten models. For each model, the all-user/Strict/L=32/100% configuration is shared across T1–T4. This gives 140 task memberships and 110 unique runs. A run ID combines the model name and the first 12 digits of the SHA-256 digest of its sorted, compact configuration JSON. Training subsets are nested. The same seed permutes each class independently, takes the first max(1, floor(n × fraction)) examples per class, and sorts the combined positions. Training proportions of 100%, 50%, 10%, and 1% correspond to 8,531,799, 4,265,899, 853,179, and 85,317 rows. Validation and both tests preserve their original cohorts and prevalence.

- The run table records elapsed fit time in seconds, labeled training size, validation AP, thresholds, device, dimensions, and actual model size. Timing covers the fitter call, which can include feature assembly, checkpoint creation or loading, validation, and neural feature importance. The subsequent export of the three prediction files and metrics is outside this timer. [Run table](runs.csv)
- The metric table contains 330 run-year rows and every stored scalar metric. The 2017 inference time is blank because already computed validation scores are reused. The 2018 and 2019 inference times include feature assembly and batch scoring. Per-row time divides total time by row count. Hardware differs across runs. [Metric table](metrics.csv)
- The combined table adds task memberships, settings, labeled training counts, training times, thresholds, and devices to the 330 metric rows. Each yaml_configuration_key identifies a complete saved configuration. Paired AP differences match conditions within each model. [Combined results](all_results.csv) · [Paired AP differences](paired_ap_deltas.csv) · [Run configurations](../configs/run_configurations.yaml)
- Task tables contain shared rows and can be joined to run metadata by ID. [Memberships](task_membership.csv) · [T1](T1.csv) · [T2](T2.csv) · [T3](T3.csv) · [T4](T4.csv) · [Combined task table](all_tasks.csv)
- scikit-learn AP uses step integration. AUPRC uses trapezoidal PR integration, and AUROC uses the area under ROC. The F1 threshold maximizes F1 on the 2017 PR curve, with the first argmax resolving ties. Fixed review and hold thresholds are the 99th and 99.9th percentiles of 2017 scores (method=higher). Threshold comparisons are inclusive, and the fixed review rate includes holds. Metrics are computed separately by year.
- Budgeted ranking reviews k = max(1, floor(n × budget)) transactions in descending score order, breaking ties by ascending row ID. Precision is TP/k, and recall is TP divided by yearly positives. Fixed-threshold coverage can vary with ties and temporal shift.
- Each representative is selected by its family's highest 2017 AP, then reported across all three years. Test-set maxima are descriptive comparisons. The saved results use one prespecified seed. [Family representatives](representative_results.csv)

The application selects its default bundle by the same validation AP criterion. [PR, ROC, and review curves](../curves/CURVES.md)
