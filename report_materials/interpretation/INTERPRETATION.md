# 高风险交易和误判

交易级表以全项目 2017 AP 最高的 `toloka_transformer-c3446806763d` 为主。它使用 all_user、Strict、L=128 和全量训练。2017、2018、2019 分别取前 1% 作为审核集合，保留所有 TP、FP 和 FN。名单、金额、时间、支付、原始/分组 MCC 及历史统计由现有预测 row_id 与原始数据、特征存储连接。每年 `cases_*.csv` 覆盖所有需审核或实际为欺诈的行。TN 计数见 [representative_confusion.csv](representative_confusion.csv)，该表另含十个模型家族的 2017 最优配置在 top-1%、固定 F1、固定 review 和固定 hold 下的完整混淆计数。

| 年份 | 审核量 | TP | FP | FN | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| 2017 | 17,672 | 1,961 | 15,711 | 503 | 11.10% | 79.59% |
| 2018 | 17,621 | 2,174 | 15,447 | 566 | 12.34% | 79.34% |
| 2019 | 17,635 | 2,421 | 15,214 | 579 | 13.73% | 80.70% |

- [2018 分类汇总](outcomes_2018.csv) 和 [2019 分类汇总](outcomes_2019.csv) 显示，以源数据金额单位计，TP 中位数为 3.545/10.86，FP 为 30.14/28.805，FN 为 40.075/35.47。2018/2019 的 24h 平均历史笔数，TP 为 4.87/4.72，FP 为 3.73/3.65，FN 为 3.94/3.93。
- 按窗口内同商户零匹配定义的“新商户”比例，2018/2019 TP 为 67.30%/65.63%，FP 为 49.96%/49.95%，FN 为 43.46%/47.67%。相应特征由源历史重算用于描述序列行为。该模型的输入是交易序列。
- [2018 小时统计](hours_2018.csv) 中 FN 绝对数最多是 12 点（50）；[2019 小时统计](hours_2019.csv) 中是 15 点（44）。[2018 grouped MCC](grouped_mcc_2018.csv) 与 [2019 grouped MCC](grouped_mcc_2019.csv) 的 FN 最大组均为 54，分别 131、134 笔。小时是原始时间戳字段。按组的错误绝对数同时受基数影响，不能直接视为误判率。
- 各年的 `raw_mcc_*.csv`、`grouped_mcc_*.csv`、`hours_*.csv`、`payment_method_*.csv` 具有相同的金额和历史统计定义。不同 scope 的 count 各自截断，same-card 与 other-card count 之和可大于 all-user 的 count。既有原汇总 `prior_report_high_risk_*.csv` 提供 2018/2019 按原 MCC × 小时的前 1% 交叉表。
- [feature_importance.csv](feature_importance.csv) 含 110 个运行的已保存重要性。XGBoost 为 gain，Logistic 为预处理后（含 one-hot）系数绝对值。神经模型用 2017 的 128 个种子固定样本，对每个字段以 batch roll(1) 扰动，报告概率绝对变化均值。序列和 token 模型只扰动当前时点；tabular 模型可扰动已有的聚合列。对默认模型，amount、grouped_mcc、clock_cos 的值分别为 0.005475、0.002877、0.001450。三个方法的值具有各自口径，不能横向等量比较。单字段扰动可能破坏字段间的一致性，这些结果描述模型敏感度与错误分布，无法给出因果归因。
