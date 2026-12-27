# 下游 `t3-agent-workflow-template` 实验工作流交接区模板（04_handoff_to_t3.md）

> **用途**：本模板内容作为 `S08_threats_and_t3_handoff.md` 的后半部分写入最终 `research_design.md`，并与 `proposal/handoff_to_t3.json` 保持字段一致，供 Stage 2 主控在接入 `t3-agent-workflow-template` 后直接按 `GEMINI.md` 拆单开工。

## 下游 T3 实验协作工作流交接契约

### 1. 推荐项目实验目录骨架
```text
experiment/
├── configs/                 # 统一模型、数据集、实验矩阵与随机种子配置（无硬编码密钥）
├── core/                    # L0 纯通用无业务依赖原语（数据加载、渲染/预处理、批处理、指标、缓存）
├── pipelines/               # L1 实验编排与对照调度器（面向 Protocol/ABC 编程）
├── plugins/                 # L2 不可再分最小原子策略插件（如特定载荷/触发器/目标函数）
├── scripts/                 # 训练/评测/冒烟启动脚本（发往 Linux 的 .sh 强制纯 LF）
├── tests/                   # 离线单元测试与数值等价校验（禁止顶层 import torch）
└── outputs/                 # 轻量结构化指标与图表产物（大权重与原始大数据集仅留远程）
analysis/                    # 单一权威统计账本（master_ledger.json / master_summary.md，直连 paper-writing-kit）
```

### 2. L0 / L1 / L2 风险分层模块预拆解（对齐 `GEMINI.md` 第 2 节）

| 风险层级 | 模块 / 文件路径建议 | 职责与抽象接口契约 | 推荐路由 |
| --- | --- | --- | --- |
| **L0（纯通用工程原语）** | `experiment/core/data_loader.py` 等 | 数据加载、哈希缓存、批处理调度、指标统计、绘图、离线单测（**完全去业务语义**） | 全量交主执行器 |
| **L1（双用途边界模块）** | `experiment/pipelines/runner.py` 等 | 面向 `Protocol/ABC` 的实验编排、对照过滤、日志与断点续跑（`--resume`） | 细拆后优先交主执行器 |
| **L2（最小原子切片，如有）** | `experiment/plugins/<atomic>.py` | 仅含不可再分的最小策略/目标插件，严禁混入 L0/L1 脚手架 | 动态评估；不确定时先试主执行器，遇 `policy_refusal` 走回退链 |

### 3. 远程主机环境与 Pre-Flight 启动门禁（对齐 `remote-gpu-ops.md`）
- **硬件与软件基线**：`<GPU 型号与显存、CUDA/PyTorch/Transformers 最低版本、必装加速算子与字体>`
- **远程大资产清单（严禁同步回本地）**：`<模型权重远端路径与官方下载源（ModelScope/HF）、原始大数据集远端路径>`
- **Pre-Flight 真机体检门禁**：
  1. 小样本冒烟标定：核查 GPU 利用率、显存峰值、`OMP_NUM_THREADS=4`、`PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`、批处理与单条数值等价性及 ETA；
  2. `--resume` 断点续跑幂等验证通过；
  3. 离线统计/校验脚本在无 GPU 的 Windows 本机可直接运行（无顶层 `import torch`）；
  4. 远程长跑强制使用 `.agents/scripts/exp_daemon.py` + `.agents/scripts/detached_runner.py` 零 LLM 守护看护，禁止 LLM 定时器轮询。

### 4. Step 0 与 Step 0.5 首批开工清单

| 阶段 | 启动前置条件 | 核心交付文件 | 复现资产校验断言（`verify_cmd` 建议） | 人工拍板关口 |
| --- | --- | --- | --- | --- |
| **Step 0** | 远程环境就绪 + 权重下载完成 | `experiment/outputs/step0/baseline_summary.json` | 断言 `truncation_rate == 0` 且干净基线达标 | 达标后自动进入 Step 0.5 |
| **Step 0.5** | Step 0 准入通过 | `experiment/outputs/step0_5/probe_summary.md` & `.json` | 断言所有候选方法均产出真实命中与耗时记录 | **强制人工审阅拍板后方可启动全量 Step 1 / P0** |

### 5. 不可越界的实验口径红线（执行模型禁止擅改）
1. `<红线 1：例如严禁在未记录版本号的情况下改动数据划分或将测试集泄露给调参/早停>`
2. `<红线 2：例如所有路径共享相同清洗样本与随机种子，禁用 4-bit 量化，关闭思考链>`
3. `<红线 3：例如任何重大实验变更须由主控回写更新 research_design.md（升级 v1.x），执行子 Agent 严禁改动方案文档>`
