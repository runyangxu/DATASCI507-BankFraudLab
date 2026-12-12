# 实验协议与结果表

| 任务 | 变化 | 固定条件 | 模型×条件 |
|---|---|---|---:|
| T1 | current、same_card、other_card、all_user | Strict、L=32、100% 训练 | 40 |
| T2 | Strict、Full | all_user、L=32、100% 训练 | 20 |
| T3 | L=10、32、64、128 | all_user、Strict、100% 训练 | 40 |
| T4 | 1%、10%、50%、100% | all_user、Strict、L=32 | 40 |

所有任务包含 10 种模型。各模型的 all_user/Strict/L=32/100% 在四个任务共用一次。因此是 140 个任务归属、110 个独立配置。运行 ID 由模型名和配置 JSON（键排序、紧凑分隔）的 SHA-256 前 12 位组成。训练子集使用相同 seed 分别置换正、负类，取各类 `max(1,floor(n×fraction))` 前缀，再按位置排序。比例越大覆盖比例小的集合。全量训练含 8,531,799 笔；50%、10%、1% 分别为 4,265,899、853,179、85,317 笔。验证与测试的队列和自然类别比例保持一致。

- [runs.csv](runs.csv) 一行一个运行，含训练耗时（秒）、标签样本量、验证 AP、阈值、设备、输入维数和实际模型量。训练计时从 fitter 调用开始并在结束时停止。可以含特征矩阵准备、加载或首次生成预训练 checkpoint、各 epoch 验证与神经重要性计算，因而混合了不同工作；计时不含随后统一写出的三年预测和指标表。
- [metrics.csv](metrics.csv) 一行一个运行/年份，共 330 行，包含 bundle 保存的全部标量指标。2017 推理耗时为空，代码复用已计算的验证分数；2018/2019 推理计时包括特征组装与批量预测，单笔数为总时间除以行数。计时比较需考虑不同硬件。
- [all_results.csv](all_results.csv) 将 330 组指标与任务归属、训练样本量、训练时间、阈值和设备放在同一张表，每行的 `yaml_configuration_key` 指向运行 YAML 中的完整配置。[paired_ap_deltas.csv](paired_ap_deltas.csv) 为摘要中的逐模型配对 AP 差。
- [task_membership.csv](task_membership.csv) 一行一个运行/任务。各 [T1](T1.csv)、[T2](T2.csv)、[T3](T3.csv)、[T4](T4.csv) 和 [all_tasks.csv](all_tasks.csv) 源自历史汇总文件，包含跨任务共用行。按 ID 与 [runs.csv](runs.csv) 或 [run_configurations.yaml](../configs/run_configurations.yaml) 连接获得训练耗时和完整配置。
- AP 为 sklearn average precision 的阶梯积分，AUPRC 为梯形积分，AUROC 为 ROC 梯形面积。分类 F1 使用 2017 PR 曲线上的最高 F1 阈值（并列按实现的 first argmax）。固定 review/hold 阈值是 2017 分数的 99%/99.9% quantile（`method=higher`），全部阈值比较均为 score ≥ threshold。固定 review rate 包含 hold。各年份单独计算。
- 排名预算使用 `k=max(1,floor(n×budget))`，score 降序，同分按 row_id 升序。精准率 TP/k，召回 TP/年度正类数。固定阈值可能因同分或漂移覆盖不同于预算的比例。
- [representative_results.csv](representative_results.csv) 从各模型家族以 2017 AP 选择一个配置，再报三年数值。以测试成绩查看描述性最大值属于事后比较。保存结果只覆盖一个预设 seed。

曲线见 [CURVES.md](../curves/CURVES.md)，系统中默认选用同一验证准则下的最高 AP bundle。
