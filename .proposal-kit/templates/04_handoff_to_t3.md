# 下游 `t3-agent-workflow-template` 实验工作流交接区模板（04_handoff_to_t3.md）

> **用途**：本模板内容作为 `S04_budget_engineering_and_t3_handoff.md` 的后半部分写入最终 `research_design.md`，并与 `proposal/handoff_to_t3.json` 保持字段一致，供 Stage 2 主控在接入 `t3-agent-workflow-template` 后直接按 `GEMINI.md` 拆单开工。

## 下游 T3 实验协作工作流交接契约

### 1. 推荐项目实验目录骨架与精确源 JSON 清单
```text
experiment/
├── configs/                 # 统一模型、数据集、实验矩阵与随机种子配置（无硬编码密钥）
├── core/                    # L0 纯通用无业务依赖原语（数据加载、预处理、批处理、指标、缓存）
├── pipelines/               # L1 实验编排与对照调度器（面向 Protocol/ABC 编程）
├── plugins/                 # L2 不可再分最小原子策略插件（如特定载荷/触发器/目标函数）
├── checks/                  # 离线门禁核验脚本（verify_step0.py 等，禁止顶层 import torch）
├── scripts/                 # 训练/评测/冒烟启动脚本（发往 Linux 的 .sh 强制纯 LF）
├── tests/                   # 离线夹具单元测试与权限隔离负向测试（禁止顶层 import torch）
└── outputs/                 # 轻量结构化产物（含 step0_5/probe_summary.md；大权重与原始大数据集存仓外）
analysis/                    # 零 GPU 依赖统计账本（精确源 JSON 列表 + master_ledger.json）
```

### 2. L0 / L1 / L2 风险分层模块预拆解（对齐 `GEMINI.md` 第 2 节）

| 风险层级 | 模块 / 文件路径建议 | 职责与抽象接口契约 | 推荐路由 |
| --- | --- | --- | --- |
| **L0（纯通用工程原语）** | `experiment/core/*.py`、`experiment/checks/*.py` | 数据加载、全局排重、哈希缓存、统计与离线校验单测（**完全去业务语义**） | 全量交主执行器 |
| **L1（双用途边界模块）** | `experiment/pipelines/*.py` | 面向 `Protocol/ABC` 的实验编排、隔离运行器、日志与幂等断点续跑（`--resume`） | 细拆后优先交主执行器 |
| **L2（最小原子切片，如有）** | `experiment/plugins/*.py` | 仅含不可再分的最小策略/挂钩/目标插件，严禁混入 L0/L1 脚手架 | 动态评估；保持最小纯逻辑 |

### 3. 硬件环境与三段式启动门禁（打破循环启动依赖）
- **硬件与软件基线**：`<GPU 型号与显存、CUDA/PyTorch/Transformers 最低版本、必装算子与依赖锁文件>`
- **仓外大资产清单（严禁入 Git）**：`<模型权重与原始大数据集存储根目录及来源>`
- **三段式启动边界**：
  1. **阶段 A（Pre-Flight 离线夹具单测 — Stage 2 首批任务范围）**：在无 GPU 轻量环境中用合成微型 JSON 夹具跑通 `analysis/`、`experiment/checks/verify_*.py` 与权限隔离/断点单测，打破“未跑 Step 0 却需校验真实 JSON”的依赖环；
  2. **阶段 B（计算端 Step 0 真机取证）**：一次性实测小样本利用率、数值/缓存等价、显存峰值与真实吞吐，产出 Step 0 审计与初版预算 JSON；
  3. **阶段 C（正式离线验收与零 LLM 托管）**：每阶段结束后运行下表 `verify_cmd`（缺字段/越界返回非零退出码）；长跑作业强制经 `detached_runner.py` + `exp_daemon.py` 托管，禁止 LLM 轮询。

### 4. Step 0、Step 0.5 与阶段验收开工清单

| 阶段 | 启动前置条件 | 核心交付文件 | 复现资产校验断言（`verify_cmd` 契约） | 人工拍板关口 |
| --- | --- | --- | --- | --- |
| **Step 0** | 阶段 A 离线单测通过 + 模型就位 | `analysis/step0_audit.json`、`analysis/budget_step0_forecast.json` | 断言零截断、等价校验 100% PASS、显存达标与正实测计时 | 校验预算重估阈值，通过后进 Step 0.5 |
| **Step 0.5** | Step 0 硬门禁 100% 通过 | `analysis/step05_power_gate.json`、`experiment/outputs/step0_5/probe_summary.md` | 断言先导独立排重、信号与功效定容达标、有效人工签核 | **强制人工审阅拍板后方可启动全量主实验** |

### 5. 不可越界的实验口径红线（执行模型禁止擅改）
1. `<红线 1：严禁执行子 Agent 修改 research_design.md 或 研究设计总览.md；任何重大变更须经用户批准由主控双向同步更新>`
2. `<红线 2：严禁跨集/跨权限层数据泄漏与确认集调参/筛选样本>`
3. `<红线 3：严禁破坏确定性推理、评分口径、批量/曝光预算或将失败/部分结果混入权威账本>`
