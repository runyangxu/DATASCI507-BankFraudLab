# Django 风险决策演示系统

## 架构和数据流

Django 5.2.8 提供模板页面、session auth、静态文件及 admin。Django REST Framework 3.16.1 提供交易和客户 API。数据库是本地 SQLite。Python 进程从 Blue 或配置的工作目录读取模型 registry 和 benchmark CSV，在线推理用 CPU。同服务的 `score_transaction` 处理表单和 API，执行流程如下。

1. 校验交易字段，在数据库事务中取客户与风险策略。`RiskPolicy` 当前记录 ID 为 1，若未指定 model ID，按 `(validation_ap,id)` 取最大已完成且非 validation-only 的 bundle。
2. 从同一客户的交易筛选 `timestamp < 当前时间`。按 scope 选择同卡、其他卡、全部卡或空，取最近 L 笔，倒序复原时间顺序。历史 decline 只有在 `declined=true` 且 `decline_observed_at < 当前交易时间` 时可用。
3. `FraudPredictor` 从 bundle 决定模型与特征合同。已加载预测器按 (registry path, bundle ID) 进程内 LRU 缓存，最多 4 个。Logistic 用 joblib，XGBoost 用 UBJ（CPU 单线程），PyTorch 权重经 model factory 重建，使用 CPU、eval 和 inference mode。
4. 将事件转为 Arrow 后用 DuckDB 与训练共用的特征定义，使用保存的编码器及 NumPy 数据适配器构建输入。推理输出分数，对 TabM 为成员 sigmoid 均值。
5. 取管理员覆盖阈值或 bundle 的验证分位阈值，要求 `0 <= review <= hold <= 1`。若 `score >= hold` 则 HOLD，否则若 `score >= review` 则 REVIEW，其余 APPROVE。交易与 RiskRecord 在同一原子事务持久化，RiskRecord 记录分数、model ID 和生效阈值。Admin 可记录实际 decline 并自动设定观察时间。HOLD 是演示业务决策，未接入支付网络。

## 数据库 Schema

[SQLITE_SCHEMA.md](SQLITE_SCHEMA.md) 与 [schema.csv](schema.csv) 来自对空的隔离数据库运行两条项目迁移后查询 `sqlite_master`。主要表如下。

| 表 | 关系与字段 |
|---|---|
| `transactions_customer` | ID 和名称 |
| `transactions_card` | 客户外键，唯一 card reference |
| `transactions_transaction` | 卡外键，唯一 transaction reference，时间、金额 Decimal(13,2)、支付方式、MCC、商户 ID、城市、州、decline 状态及可空观察时间。索引 `(card_id,timestamp)` |
| `transactions_riskpolicy` | 管理界面使用单行 PK 1，model ID、可空 review/hold 阈值、更新时间 |
| `transactions_riskrecord` | 交易一对一关联，model ID、score、decision、review/hold 阈值及评分时间 |

业务外键用 Django PROTECT。Django 的身份、权限、会话与迁移表由框架提供。应用使用 `USE_TZ=False`。Django ORM 中调用 `select_for_update`，SQLite 后端没有行级锁语义。演示 API 需要认证，应用代码未实现按客户隔离的对象权限，也未验证生产负载、崩溃恢复或并发授权处理。

## 页面与 API

| 方法和路径 | 行为 |
|---|---|
| `GET /accounts/login/`, `POST /accounts/login/` | 登录表单和 session 登录 |
| `POST /accounts/logout/` | 退出 |
| `GET /`, `POST /` | 交易页与评分表单，成功后 302 到详情 |
| `GET /transactions/<pk>/` | 风险分数、决策、模型、卡和金额 |
| `GET /customers/`, `GET /customers/<pk>/` | 客户目录及跨卡历史，网页最多显示 500 笔 |
| `GET /performance/` | 展示已有的 benchmark CSV |
| `GET /api/transactions/` | 最近 500 笔交易和嵌套风险记录 |
| `POST /api/transactions/` | 创建并评分，201 返回交易和 risk 对象 |
| `GET /api/customers/<pk>/` | 客户、卡和各卡交易及风险记录 |
| `/admin/` | 客户、卡、交易观察状态、风险策略和记录 |

DRF 入参包含 `reference, card, timestamp, amount, payment_method, mcc, merchant_id` 与可省略且允许空串的字段 `merchant_city, merchant_state`。MCC 范围 0–9999，payment_method 为 online/chip/swipe。输出的 `id, declined, risk` 为只读。嵌套 risk 字段为 `model_id, score, decision, review_threshold, hold_threshold, scored_at`。字段校验错误返回 400，数据库唯一冲突分支返回 409，缺 bundle 返回 503，查无对象返回 404。一般重复引用在 serializer 唯一性检验先返回 400，实际测试覆盖了这一分支。匿名 DRF 请求实测 403。

## 实测与截图

在独立临时 SQLite 中迁移，使用本地测试用户、示例客户、两张卡和三笔示例交易。评分加载真实 checkpoint `toloka_transformer-c3446806763d`，Model Performance 读取真实 benchmark。默认阈值实测 `review=0.0255144350`、`hold=0.3655575812`。一笔示例由表单打分 0.0354 并判为 REVIEW，覆盖阈值另演示 HOLD。示例决策仅用于系统测试。

18 项应用检查和 6 项浏览器捕获均通过。Django 自检报告 0 项问题。用本机回环 Django 实例与 Chrome 捕获 1440×1050 PNG。[测试记录](tests.csv) · [示例评分](system_test_example.yaml)

- [登录](screenshots/01-login.png)
- [交易表单](screenshots/02-transaction.png)
- [风险决策](screenshots/03-decision.png)
- [客户跨卡历史](screenshots/04-customer-history.png)
- [模型表现](screenshots/05-performance.png)
- [风险管理](screenshots/06-risk-administration.png)
