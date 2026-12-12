# PR、ROC 与审核预算坐标

[pr_roc_2017.csv](pr_roc_2017.csv)、[pr_roc_2018.csv](pr_roc_2018.csv)、[pr_roc_2019.csv](pr_roc_2019.csv) 均覆盖 110 个配置。数据由既有预测 Parquet 中的分数与真实标签计算。按 `id` 分组并以 `point_index` 升序连接，以 `recall, precision` 作 PR 坐标，以 `fpr, recall` 作 ROC 坐标。每个有限阈值纳入相同分数的全部行；`threshold` 列保持源浮点值，坐标保留 12 位有效数字，TP/FP 为精确整数。index=0 是高于最大分数的空预测端点（阈值留空，precision 约定为 1）。最后一个点纳入该年全部样本。

为限制 CSV 体积，各轮首先取最多 1,200 个等距阈值索引，再保留固定审核预算附近的阈值点与两个端点。各家族 [验证最优配置](selected_by_2017_ap.csv) 还保留所有 TP 增加点和最高 precision 点。每一行均是原始排序上的真实阈值点，文件是供绘图的采样坐标。计算正式的 AP、AUPRC 或 AUROC 请使用 [原始指标](../experiments/metrics.csv)，避免由采样坐标重新积分。

[review_budget.csv](review_budget.csv) 完整保存全部 110×3×5=1,650 个预算点。每行给出请求比例、实际比例、审核笔数、TP/FP/FN/TN、precision 和 recall。预算为 0.1%、0.5%、1%、2%、5%。横轴使用 `budget_fraction × 100`（设计预算）或 `budget_actual_fraction × 100`（真实执行比例），纵轴使用 `recall` 或 `precision`。严格的 top-k 同分处可能切开分数并列组，所以预算曲线应直接读该 CSV。

需要逐阈值重绘时，可在集群按 ID 和年份读取 Blue 上现有的 `results/predictions/<id>/<year>.parquet`，直接把 `is_fraud` 和 `score` 送入 `sklearn.metrics.precision_recall_curve(..., drop_intermediate=False)` 和 `roc_curve(..., drop_intermediate=False)`。这一步只读取既有预测。
