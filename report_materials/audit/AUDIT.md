# Synthetic Artifact Audit

[shortcut_baselines.csv](shortcut_baselines.csv) 是最终监督队列上已保存的单字段模型结果。五个字段分别为 geography、merchant ID、raw MCC（CSV 字段名 `mcc`）、grouped MCC、支付方式（`use_chip`）。从 2012–2016 分组计算 `p(c)=(fraud_c+20π)/(n_c+20)`，其中 `π=14411/8531799`，未见类别回退到 `π`。2017、2018、2019 独立计算 AP、ROC AUC，按相同分数合并计数。这里使用的是原审计留存的模型输出。

| 单字段 | AP 2017 | AP 2018 | AP 2019 | ROC AUC 2017 | ROC AUC 2018 | ROC AUC 2019 |
|---|---:|---:|---:|---:|---:|---:|
| Geography | 0.00452 | 0.00527 | 0.00624 | 0.74107 | 0.74996 | 0.76552 |
| Merchant ID | 0.18389 | 0.23190 | 0.19531 | 0.87002 | 0.87236 | 0.87585 |
| Raw MCC | 0.13760 | 0.17322 | 0.14441 | 0.89019 | 0.88687 | 0.89871 |
| Grouped MCC | 0.13178 | 0.16616 | 0.12142 | 0.86263 | 0.86297 | 0.87227 |
| Payment method | 0.00491 | 0.00582 | 0.00679 | 0.78184 | 0.80285 | 0.81310 |

- [geography_by_year.csv](geography_by_year.csv) 按最终年度队列。Online 优先按标准化支付方式识别，其余交易按州缺失或 sentinel 标记 unknown、美国州及 DC 代码标记 domestic、其余标记 foreign。2017/2018/2019 的 foreign 交易分别有 30,281/29,405/30,349 笔，最终标签中的欺诈数均为 0。2018/2019 的 online 欺诈率为 0.75250%/0.86364%，domestic 为 0.06902%/0.06930%。[raw_geography_by_year.csv](raw_geography_by_year.csv) 为筛选前口径。
- [merchant_id_bias.csv](merchant_id_bias.csv)、[mcc_bias.csv](mcc_bias.csv)、[grouped_mcc_bias.csv](grouped_mcc_bias.csv) 和 [use_chip_bias.csv](use_chip_bias.csv) 按最终监督 split、字段取值列出样本量、欺诈量、欺诈率。Grouped MCC 行由同 split 中的 raw MCC 计数按现有映射相加后计算比率。[mcc_grouping_map.csv](mcc_grouping_map.csv) 保存实际观察到的映射。
- Grouped MCC 仍携带很强的类别信号，Strict 特征组包含该字段、支付方式和商户重复行为。Full 进一步显式输入商户身份、原始 MCC 和位置类别。单字段结果反映该合成数据的标签分布与字段关联，应结合自然欺诈率与跨年变化解释。
- [earlier_shortcut_baselines.csv](earlier_shortcut_baselines.csv) 是早期原始队列审计的留档。引用论文中的最终审计请使用 `shortcut_baselines.csv`。
