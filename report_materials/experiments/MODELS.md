# 已运行模型结构与训练配置

配置以 [benchmark.yaml](../configs/benchmark.yaml) 和保存的 [逐次配置](../configs/run_configurations.yaml) 为准。在 [model_sizes.csv](model_sizes.csv) 可按实验 ID 查参数量，所有神经模型参数均由实际保存的权重形状与代码定义相互核验，含冻结参数。Logistic 的计数为 fitted one-hot 展开后的系数加截距。XGBoost 记录实际保留树、叶与内部决策节点数。下表代表配置按各家族最高 2017 AP 选择。

| 模型 | 实际实现 | 代表配置参数总量 / 可训练 |
|---|---|---:|
| Logistic | 数值中位数填补及标准化，类别 one-hot（未知忽略），输入 (x) 经一层 `sigmoid(w·x+b)`，LBFGS，C=1，最多 150 次迭代 | 77,768 / 77,768 |
| XGBoost | CPU hist QuantileDMatrix，混合连续和原生类别字段，binary:logistic。最大深度 6，eta 0.15，max_bin 128，最多 250 轮，validation AP patience 20，保存最佳轮前缀 | 244 棵树 |
| MLP | 类别逐字段 8 维 embedding，拼接连续输入，`d→64→64→1`，两层 GELU 和 dropout 0.1 | 8,561 / 8,561 |
| TabM | 相同 tabular 编码，`d→64→64→1`，两层 ReLU 和 dropout 0.1，K=8，共享权重，逐成员输入缩放、输出缩放、偏置 | 12,000 / 12,000 |
| LSTM | 类别各 16 维，类别展平与数值分别经过 `Linear→GELU→Linear` 投影到 64 后相加，2 层 64 维 LSTM，dropout 0.1，最后层 hidden→1 | 79,137 / 79,137 |
| Toloka Transformer | 与 LSTM 一致的双投影，类别 embedding 前加单层 16 维、4 头、FFN 64 的字段 Transformer 混合。时间层为 2 层 pre-norm causal Transformer，宽 64、4 头、FFN 256、GELU、dropout 0.1、最终 LayerNorm，129 个学习位置，取末格→1 | 124,209 / 124,209 |
| TabBERT+MLP | 冻结 TabBERT，当前事件 64 维 embedding，`64→64→64→1`，GELU、dropout 0.1 | 1,392,753 / 8,385 |
| TabBERT+LSTM | 冻结 TabBERT，将有效的 64 维逐事件 embedding 序列输入 2 层 64 维 LSTM，末层 hidden→1 | 203,985 / 66,625 |
| TabBERT+TabM | 冻结 TabBERT，取当前事件 64 维 embedding，用 K=8 的同型 TabM head | 1,396,224 / 11,856 |
| TabBERT+Transformer | 冻结 TabBERT，逐事件 embedding 再输入一组宽 64、4 头、2 层的同型 causal Transformer，取末格→1 | 245,777 / 108,417 |

时间 Transformer 的位置索引右对齐，每个步可访问有效且因果允许的键。填充查询允许对角键，避免没有合法键；无效 padding 不能成为其他位置的键。LSTM 以有效长度左移并 pack，取最后层有效 hidden。TabM 按成员计算 BCE，预测取成员 sigmoid 的平均值。其余神经模型为单 logit BCE。TabM、Toloka Transformer 和 TabBERT 是 BankFraudLab 内的实际实现，配置按本项目代码和产物定义。

## 监督训练

Seed 507，PyTorch AdamW、学习率 0.001、默认 weight decay 0.01，梯度范数 clip 2.0。最多 5 epoch，2017 AP 严格改善时保存，连续 2 次未改善则提前停止，随后重新加载最佳 checkpoint。MLP 与 TabM batch 512，其他神经模型 batch 256。GPU 运行 4 个 DataLoader workers、训练 shuffle、pinned memory 与非阻塞传输。样本规模和实际设备逐运行记录，存在一个早期 MLP 的 CPU 运行。神经损失不做类别加权，子集按 class 分层。XGBoost 和 Logistic 均在 CPU，XGBoost 使用固定参数与早停 AP。YAML 中 tuning 网格供单独的验证任务使用，本包的 110 个运行以 bundle 中的实际参数为准。

## TabBERT 预训练与 embedding

- 从 2012–2016 的可观察事件（包含没有监督标签的事件）无放回抽取 250,000 个当前事件，seed 507。每个训练样本按同样 scope/长度/字段构造。代码先取截断历史，再去掉 warmup 记录，预训练历史不延伸到 2017。T4 下游标注比例变化时，预训练事件预算保持 250,000。
- 每字段 token 表额外预留专属 mask ID，每字段 embedding 宽 16，并加学习字段类型向量。字段层为宽 16、4 头、FFN 64 的单层 Transformer，经展平和线性映射到 64 维交易向量。时间层为 2 层、4 头、FFN 256，使用 129 个学习位置、dropout 0.1。序列掩码区分 padding。
- 在有效位置中，以 0.15 概率选中 token ≥2 的字段，换成该字段专用 mask token。时间注意力在预训练中的给定上下文内为双向。每字段一个线性分类器，用交易向量恢复被掩码 token，所有被掩码交叉熵求和后除以被选 token 数。AdamW，lr 0.001，batch 64，3 epoch，grad clip 2.0。持久化 encoder 权重与预算元数据。
- 下游舍弃掩码 decoder，encoder 设 eval、冻结、`torch.no_grad()`，切换到因果时间掩码，在线于每个 batch 提取右对齐 64 维 embedding。MLP/TabM 取最后一格，LSTM/Transformer 使用完整有效向量序列。保存结果包含 8 个不同 checkpoint，复用键包含 scope、length、feature-set、seed、dataset revision 和预训练设置，具体映射见 [shared_pretraining.yaml](../configs/shared_pretraining.yaml)。
