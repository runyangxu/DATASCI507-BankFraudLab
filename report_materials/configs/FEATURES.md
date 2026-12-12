# Strict Behavioral 与 Full 输入

按 `src/data/features.py`、`src/data/history.py`、`src/data/dataset.py`、`src/architectures/data.py` 和保存的 bundle 核对。每个运行的完整输入顺序与真实词表基数见 [run_configurations.yaml](run_configurations.yaml)。标准化参数及全部分箱边界在 [numeric_encoders.yaml](numeric_encoders.yaml)。

## 当前交易字段

下表为原始公式。连续和指示特征在特征存储中统一为 float32。令 `a` 为原金额，`m=abs(a)`，`h` 为原时间戳小时，`i` 为分钟，`w=ISO weekday−1`（周一为 0），`M` 为 1–12 月。没有额外时区换算。

| 顺序与字段 | 公式或取值 |
|---|---|
| 1 `amount` | `a`，有符号 |
| 2 `log_amount` | `sign(a) ln(1+m)` |
| 3 `refund` | `1[a<0]` |
| 4 `amount_cents` | `round(100 m) mod 100`，DuckDB ROUND |
| 5 `round_10` | `1[m>0 且 m mod 10=0]` |
| 6 `round_100` | `1[m>0 且 m mod 100=0]` |
| 7 `micro_amount` | `1[0<m<0.10]` |
| 8 `hour` | `h` |
| 9 `minute` | `i` |
| 10 `weekday` | `w` |
| 11 `month` | `M` |
| 12 `weekend` | `1[w>=5]` |
| 13–14 `clock_sin`, `clock_cos` | `sin/cos(π(60h+i)/720)` |
| 15–16 `weekday_sin`, `weekday_cos` | `sin/cos(2πw/7)` |
| 17–18 `month_sin`, `month_cos` | `sin/cos(π(M−1)/6)` |

Strict 类别字段依次为 `payment_method`（trim + lowercase 后映射 online、chip、swipe）和 `grouped_mcc`（ICAIF IBM CCF 规则，经项目实现）。Full 在其后追加 `raw_mcc`（原 MCC）、`merchant_id`（原 ID）、`merchant_city`、`merchant_state`（大写、去首尾空白、空串为缺失）。各字段在存储中用 int32 字典码。按有效训练样本建立词表，非空取值按字符串排序从 2 开始，0 留给 padding，1 为缺失或未见。神经模型入参类别和 token 为 int64。XGBoost 和 Logistic 共享 float32 的混合矩阵，再由模型按字段类型处理。

Grouped MCC 转换按顺序执行。非正数返回 0，3000–3999 按 3300 和 3500 分界映射到 3000/3300/3500，5815–5818 合并为 5815，剩余 5700–7999 用整除 10，1499 和大于等于 10000 的编码原样保留。其余先检查特殊表，否则取十进制前两位。特别表为 `5172→5169, 5137→5139, 5044/5021→5111, 5085/5039/5074→5099, 5065/5072→5045`，其余特殊保留的原码为 `5169, 5192, 5122, 5139, 5111, 5099, 5094, 5047, 5013, 5051, 5046, 5045`。实际映射见 [mcc_grouping_map.csv](../audit/mcc_grouping_map.csv)。

## 历史窗口和聚合字段

索引按卡或用户分组并按时间排序，二分定位 `t_i<t` 的记录，排除当前及同时间戳事件。取符合 scope 的最近 L 条，按时间从旧到新。Same-card 以原卡键选历史。Other-card 以同用户不同卡筛选后再取最近 L 条。All-user 保留本人所有卡。Current 没有历史，聚合字段不存在。验证和测试可以读取更早 split 的事件。

令 `H` 为截断后历史，`v_i=abs(a_i)`，`d_i` 为历史错误观察指示。`errors` 转为大写并 trim 后，只要非 NULL 且不在 `'', 'NA', 'N/A', 'NULL', 'NONE'` 中就设为 1。当前 decline 不作为当前输入。所有以下聚合字段是 float32，空值在经典模型矩阵保留为 NaN。

| 字段或字段组 | 计算 |
|---|---|
| `count`, `sum`, `mean`, `std` | 历史条数、幅度总和、算术均值、总体标准差。空时 count/sum=0，mean/std=NaN |
| `amount_zscore` | `(abs(a)−mean)/std`，仅 std > 0 |
| `gap_seconds` | 当前与最后一条历史相隔秒数，空时 NaN |
| `merchant_first`, `merchant_visits`, `merchant_gap_seconds` | 对原始商户键做相等匹配。依次为无匹配指示、匹配数、距最近匹配的秒数。无匹配时为 1、0、NaN |
| `declines` | `Σd_i` |
| `count_1h`, `sum_1h`, `mean_1h`, `declines_1h` | 对 `t−3600s <= t_i < t` 的截断历史子集计算 count/sum/mean/declines |
| `count_24h`, `sum_24h`, `mean_24h`, `declines_24h` | 同上，窗口 86,400 秒 |
| `count_7d`, `sum_7d`, `mean_7d`, `declines_7d` | 同上，窗口 604,800 秒 |
| `count_30d`, `sum_30d`, `mean_30d`, `declines_30d` | 同上，窗口 2,592,000 秒 |

Full tabular 追加以下六项，字段顺序同表。有效州位置键取 hash(state)，有效城市键取 hash(state, city)。缺失键编码为 0。当前地点缺失时，对应访问数和间隔均为 NaN。

| 字段 | 计算 |
|---|---|
| `same_state_as_previous` | 与最新历史交易同州的指示。任一州不可用时 NaN |
| `same_city_as_previous` | 与最新历史交易同 city-state 的指示。任一地点不可用时 NaN |
| `state_visits`, `city_visits` | 相同键历史笔数，当前有效而无匹配时为 0 |
| `state_gap_seconds`, `city_gap_seconds` | 最近匹配相隔秒数，无匹配时 NaN |

## 输入形状与预处理

| 表示 | Strict | Full |
|---|---|---|
| Tabular，current | 18 float32 + 2 类别 | 18 float32 + 6 类别 |
| Tabular，含历史 | 44 float32 + 2 类别 | 50 float32 + 6 类别 |
| Sequential | `[B,L+1,18]` float32，`[B,L+1,2]` int64，`[B,L+1]` bool | 类别宽 6，其余同左 |
| TabBERT tokenized | `[B,L+1,20]` int64，`[B,L+1]` bool | token 宽 24，其余同左 |

- Tabular MLP/TabM 在当前 18 项上执行 `(x−μ)/σ`，将非有限值设为 0，历史聚合输入另做 signed log1p。XGBoost 直接使用 float32、原聚合及类别类型标记，Logistic 使用训练拟合的中位数填补、标准化及 one-hot。神经 tabular 的类别 embedding 每字段宽 8。
- Sequential 左侧补零，当前交易总在最后一格，布尔 mask 区分有效与 padding。18 个连续项按训练编码器标准化，NaN 转 0。Input 含当前和过去行的相同字段，序列模型通过事件序列编码过去行为。历史聚合列和历史 decline 标志只进入 tabular 表示，其他表示不含这些列。序列长度为 11、33、65、129 步，取决于 L。
- TabBERT 数值编码按训练边界 `searchsorted(edges,x,side=right)+2`，非有限数为 1，类别字典码沿用。边界是有效训练集 `hash(row_id)%16=0` 样本的 6.25% 至 93.75% 的等距概率分位，去重。相同样本估计数值均值和总体标准差，零尺度用 1。
- 用户和卡 ID 用于历史检索；Strict 仍使用商户 ID 相等匹配，但无原 ID 输入。Year、显式 geography、scenario、发布者 split 和过去的欺诈标签都不直接作为模型输入。
