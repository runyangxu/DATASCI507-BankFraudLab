# PR, ROC, and review-budget coordinates

Each annual CSV covers 110 configurations. Coordinates are computed from the saved prediction scores and labels. Group by id and connect points in ascending point_index. Plot recall against precision for PR and fpr against recall for ROC. Each finite threshold includes every row tied at that score. Thresholds preserve the original floating-point values, coordinates have 12 significant digits, and TP and FP are exact integers. Index 0 denotes the threshold above the maximum score, with a blank threshold and precision set to 1. The final point includes all observations for that year. [2017](pr_roc_2017.csv) · [2018](pr_roc_2018.csv) · [2019](pr_roc_2019.csv)

Each run keeps up to 1,200 evenly spaced threshold indices, plus both endpoints and points near each review budget. A family's validation-selected representative also retains every point where TP increases and the highest-precision point. Each exported row is a real threshold point. Use the saved metrics for reported AP, AUPRC, and AUROC. [Validation-selected configurations](selected_by_2017_ap.csv) · [Saved metrics](../experiments/metrics.csv)

All 1,650 budget points (110 configurations × 3 years × 5 budgets) are included. Each row gives the requested and realized fractions, reviews, TP, FP, FN, TN, precision, and recall. Budgets are 0.1%, 0.5%, 1%, 2%, and 5%. Plot budget_fraction × 100 or budget_actual_fraction × 100 on the horizontal axis. Strict top-k can split ties, so plot budget curves directly from this table. [Budget points](review_budget.csv)

For every distinct threshold, read is_fraud and score from the saved predictions at results/predictions/<id>/<year>.parquet and use sklearn.metrics.precision_recall_curve and roc_curve with drop_intermediate=False.
