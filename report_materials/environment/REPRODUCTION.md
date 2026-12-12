# 环境证据、命令及引用

## 项目与运行证据

- 探查时 Home checkout 尚无 Git commit 或 remote。完整文件清单见 [PROJECT_TREE.md](PROJECT_TREE.md)，SHA-256 见 [source_sha256.csv](source_sha256.csv)。这是整理时的来源快照，个别调度脚本可能在实验期间更新。实验配置以每个 bundle 和现存日志为依据。
- [run_job_map.csv](run_job_map.csv) 从日志的最终 2019 AP 行定位 110 个配置的作业。23 个 CPU 运行包括 Logistic、XGBoost 和一个早期 MLP。87 个 GPU 运行中 51 个 NVIDIA B200、36 个 NVIDIA RTX PRO 6000 Blackwell Server Edition。[slurm_jobs.csv](slurm_jobs.csv) 保存原作业的分配、分区、节点、起止时间及状态。连续数组 job `54558963_0` 使用 B200，`54558963_1` 使用 RTX PRO 6000，一次申请一个 GPU、8 CPU、32 GB 主机内存。保留的取消条目是调度分片状态，110 份最终配置均有结果。
- 集群在 RHEL 9 系列节点，Slurm 特征记录包含 AMD Milan、AMD Rome、AMD Turin、Intel Emerald；节点规格与本作业分到的资源分别见 [slurm_nodes.csv](slurm_nodes.csv) 与作业表。CPU 作业按表中实际请求资源解读。GPU 显存峰值是 PyTorch 分配量，并非 GPU 显存容量。原产物未记录每次运行的已安装驱动版本。
- 使用相同 Python 3.13.7 环境族。GPU 启动日志中的真实 torch 为 2.9.1+cu128、CUDA runtime 为 12.8。当前 CPU 分析/演示环境为 PyTorch 2.9.1+cpu、DuckDB 1.4.4、NumPy 2.5.5、PyArrow 22.0.0、scikit-learn 1.8.0、XGBoost CPU 3.1.3、Django 5.2.8、DRF 3.16.1。[其他依赖版本](software_demo_and_analysis.csv)
- Slurm 耗时包含启动和推理与其他作业内工作，`runs.csv` 的训练计时是 bundle 内部记录。跨设备及 cache reuse 的耗时保留原始条件。

## 命令索引

下列命令用于复现或查找原流程。整理材料时仅执行读取、派生统计、Django 测试与截图。提交训练类命令会启动训练。

```bash
repo_dir=/home/rx23.fsu/BankFraudLab
work_dir=/blue/yd24f.fsu/rx23.fsu/BankFraudLab
cd "$repo_dir"
export PYTHONPATH="$repo_dir"
cpu="$repo_dir/.venv-stage1/bin/python"
gpu="$repo_dir/.venv-gpu/bin/python"

# 数据下载与单次审计/预处理入口
"$cpu" -m src.data.download --output "$work_dir/data/raw/cardhistory_fraud"
"$cpu" -m src.data.pipeline --data "$work_dir/data/raw/cardhistory_fraud" --work-dir "$work_dir" --stage all

# 可用于检查已有日志和实际资源
sacct -X -j 54392039,54392221,54454865,54533792,54533813,54558963,54533793
rg 'CUDA verified|^Starting |2019: AP=' "$work_dir/logs"

# 通用 CPU array 入口（示例为 11 个 XGBoost 配置）
sbatch --array=0-10%1 --chdir="$work_dir" --output="$work_dir/logs/repro-cpu-%A_%a.log" \
  scripts/benchmark.slurm "$repo_dir" "$work_dir" "$cpu" --model xgboost

# 实际连续分配采用 batch 模式，一次占一个 GPU
sbatch --array=0-3%1 --time=12:00:00 --account=yd24f.fsu --qos=yd24f.fsu \
  --chdir="$work_dir" --output="$work_dir/logs/repro-gpu-%A_%a.log" \
  scripts/train_gpu.slurm "$repo_dir" "$work_dir" "$gpu" batch \
  --config "$repo_dir/configs/benchmark.yaml" --batch-minutes 710 \
  --failures-file "$work_dir/logs/repro-gpu-failures.json"

# 项目的既有结果表和图生成入口
"$cpu" -m src.interpret --config configs/benchmark.yaml --work-dir "$work_dir"

# Django 使用独立的数据库文件并读取现有模型
export BANKFRAUD_WORK_DIR="$work_dir"
export BANKFRAUD_DATABASE=/tmp/bankfraud-demo.sqlite3
"$cpu" banking_system/manage.py migrate
"$cpu" banking_system/manage.py check
"$cpu" banking_system/manage.py createsuperuser
BANKFRAUD_DEBUG=1 "$cpu" banking_system/manage.py runserver 127.0.0.1:8000
```

## 项目实际引用

- 核心数据与对比实现 · Toloka CardHistory-Fraud。[数据卡](https://huggingface.co/datasets/toloka/CardHistory-Fraud) · [上游代码](https://github.com/Toloka/CardHistory-Fraud)
- 时序评估协议与 MCC 分组参考 · Mašková 与 Šmídl，*A Standardized Training and Evaluation Protocol for Sequential Fraud Detection*（ICAIF 2026）。[论文 DOI](https://doi.org/10.1145/3858063.3858860) · [基准代码](https://github.com/masenka31/fraud-benchmark) · [项目记录的 IBM CCF 特征文件](https://github.com/masenka31/fraud-benchmark/blob/master/src/fraud_benchmark/experiments/features/ibm_ccf.py)
- TabBERT 编码参考 · Padhi 等，*Tabular Transformers for Modeling Multivariate Time Series*（ICASSP 2021）。[论文](https://arxiv.org/abs/2011.01843) · [TabFormer 代码](https://github.com/IBM/TabFormer)
- TabM 参考 · Gorishniy、Kotelnikov 与 Babenko，*TabM: Advancing Tabular Deep Learning with Parameter-Efficient Ensembling*（ICLR 2025）。[论文](https://arxiv.org/abs/2410.24210)
