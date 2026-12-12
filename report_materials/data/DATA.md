# 数据版本、队列与数据字典

使用 Toloka CardHistory-Fraud，固定 revision `71136b34bbb14fc7b6e96de86f3a8dc9c6d9ef2a`。发布包含 13 个交易 Parquet 分片、episode 和 reissue 元数据。原始审计核对了发布者指纹和校验和。实验按项目自行定义的交易年份切分，发布者的 `split` 字段只作为来源数据保留。下载清单见 [dataset_release.yaml](../configs/dataset_release.yaml)。[固定数据版本](https://huggingface.co/datasets/toloka/CardHistory-Fraud/tree/71136b34bbb14fc7b6e96de86f3a8dc9c6d9ef2a)

| 项目 split | 年份 | 原始交易 | 原始正类 | 进入事件流 | 监督样本 | 监督欺诈 | 监督欺诈率 |
|---|---|---:|---:|---:|---:|---:|---:|
| warmup | 1991–2011 | 10,732,066 | 46,755 | 10,732,066 | 0 | 0 | — |
| train | 2012–2016 | 8,556,609 | 39,221 | 8,556,609 | 8,531,799 | 14,411 | 0.16891% |
| validation | 2017 | 1,768,906 | 4,133 | 1,768,906 | 1,767,237 | 2,464 | 0.13943% |
| test_2018 | 2018 | 1,766,932 | 7,556 | 1,766,932 | 1,762,116 | 2,740 | 0.15549% |
| test_2019 | 2019 | 1,767,960 | 7,371 | 1,767,960 | 1,763,589 | 3,000 | 0.17011% |
| outside | 2020 | 344,827 | 704 | 0 | 0 | 0 | — |
| 合计 | 1991–2020 | 24,937,300 | 105,740 | 24,592,473 | 13,824,741 | 22,615 | 0.16358% |

原始记录涉及 2,000 用户、6,139 卡。年份先限制到 1991–2019。2012–2019 再将 IBM original fraud 与 blocked-card attempt 的监督标签置空，合计分别 15,959 和 19,707 行。1991–2011 全部只作历史。被剥离标签的交易仍可在其时间之后进入历史，保留历史交易的可观察属性。历史可跨年度与 split；后续年度交易只读取过去事件，历史从不使用过去的欺诈标签。模型的 split 只接受预定义项目队列内的有标签样本。

- [filter_by_year.csv](filter_by_year.csv) 将原始年度量、原始欺诈量和率与保留事件、最终监督量、最终欺诈量和率对齐。另有 [原始年度](raw_txn_year.csv)、[最终年度](txn_year.csv)、[原始 split](raw_project_split.csv)、[最终 split](project_split.csv) 及 [场景分解](scenario_by_year.csv)。
- [missingness.csv](missingness.csv) 和 [missingness_by_split.csv](missingness_by_split.csv) 中 NULL 或 trim 后为空计为缺失。merchant ZIP 在该版本中天然缺列，单列以 `available_in_release=False` 标注。字符串 sentinel 可能在特定特征或审计另做规范化，缺失率按本段口径解读。`errors` 为空通常表示无错误记录。原始统计见 [raw_missingness.csv](raw_missingness.csv)。
- [amount_distribution.csv](amount_distribution.csv) 按 split 和最终标签给出原金额最小值、均值、样本标准差、分位数、最大值及负金额笔数。分位数为 DuckDB `approx_quantile`。原始口径按 label source 汇总，见 [raw_amount_summary.csv](raw_amount_summary.csv)。金额分布坐标 [amount_histogram_by_split.csv](amount_histogram_by_split.csv) 以正、负、零分开；非零金额组的 bin `b = floor(10 log10(|amount|))`，幅度区间为 `[10^(b/10), 10^((b+1)/10))`。原金额保持发布包的单位与精度。
- `merchant_id` 和 `row_id` 是标识符，商户 ID 可为带符号 64 位整数。读入电子表格时将标识列指定为文本以保留最后几位。
