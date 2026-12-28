# 完整科研工作流全景指南（Research Lifecycle）

本文档定义三套独立仓库如何无缝串联为一个完整的端到端科研工作流：

| 阶段 | 对应仓库 | 核心交付物 | 推荐目录位置 |
| --- | --- | --- | --- |
| **Stage 1：选题调研与方案生成** | `research-proposal-kit`（本仓库） | `proposal/01_feasibility_report.md`、`research_design.md`（Agent 执行规范）、`研究设计总览.md`（人工检阅决策版）、`proposal/handoff_to_t3.json`、`proposal/GLOSSARY_seed.md`、`experiment/EXPERIMENT_TRACKER.md`、`experiment/EXPERIMENT_LOG.md` | 研究项目根目录（工具放 `.proposal-kit/`） |
| **Stage 2：实验开发、远程跑数与统计** | [`t3-agent-workflow-template`](https://github.com/siyang190324/t3-agent-workflow-template) | `experiment/` 代码与产出（实时维护 `EXPERIMENT_TRACKER.md` & `EXPERIMENT_LOG.md`）、`analysis/` 权威统计账本、修订后的 `research_design.md (v1.x)` 及同步更新的 `研究设计总览.md` | 研究项目根目录（工具放 `.agents/`） |
| **Stage 3：论文写作、图表制作与投稿** | [`paper-writing-kit`](https://github.com/siyang190324/paper-writing-kit) | LaTeX 源码、统一色板矢量 PDF 图、可编辑 `.pptx` 原理图、`GLOSSARY.md`、投稿 PDF | 独立论文仓库或 `paper/` 目录（双仓隔离） |

---

## 1. 为什么采用“三仓解耦 + 契约衔接”架构

1. **命名空间零冲突**：
   - `t3-agent-workflow-template` 的 `check_workflow_consistency.py --strict-crlf` 会把 `.agents/scripts/` 和 `.agents/skills/` 中未登记在 `workflow-meta.json` 的文件视为告警/报错。
   - 本仓库将全部方案工具与模板独立放在 `.proposal-kit/`、规则写在 `PROPOSAL_WORKFLOW.md`、模型表写在 `proposal-models.yaml`。当项目从 Stage 1 进入 Stage 2 并接入 `t3-agent-workflow-template` 时，两套目录互不干扰，一致性校验 100% 通过。
2. **职责边界清晰（人机分离）**：
   - Stage 1（方案生成）中，**所有外部对手模型严格只读**，只负责文献核查质疑、漏洞批判与逐节协商，文档撰写权唯一归主控；最终交付面向 Agent 执行的精简 4 节 `research_design.md` 与面向人工检阅拍板的 `研究设计总览.md`（双向同步）。
   - Stage 2（实验执行）中，主控依据 `research_design.md`（§4 交接区）与 `handoff_to_t3.json` 拆解 L0/L1/L2 工程任务委派给执行模型，执行模型严禁擅自修改 `research_design.md`。
   - Stage 3（论文写作）中，写作角色唯一溯源至 Stage 2 产出的权威统计账本、`proposal/GLOSSARY_seed.md` 以及 `proposal/reviews/` 中沉淀的审稿质疑，不再在 Stage 1 提前固化论文版面预算。
3. **云端权威源维护**：
   - 三个仓库各自独立演进，通用规则沉淀后直接回推到对应模板仓库，再同步到具体科研项目。

---

## 2. Stage 1 → Stage 2 无缝交接规程（Proposal → T3 Experiment）

当 Stage 1 完成 Phase 3 终审签核（`global_audit` 为 `accepted` 或 `accepted_with_patches` 且未 `STALE`）、生成 `研究设计总览.md` 并经用户确认、运行 `proposal_tools.py check --strict` 通过且执行 `proposal_tools.py export-handoff` 后，按以下 5 步切换并推进实验阶段：

### 第 1 步：核对交付件与进度活文档齐全
- [ ] 根目录 `research_design.md`（版本号 `v1.0`，精简 4 节 Agent 执行契约，含 §4「下游 T3 实验工作流交接区」）
- [ ] 根目录 `研究设计总览.md`（≤ 300 行，已与 `research_design.md` 同步并经人工检阅确认）
- [ ] `proposal/handoff_to_t3.json`（机器可读的阶段列表、RQ 清单、`global_audit_status: accepted | accepted_with_patches`、执行门禁与首单建议）
- [ ] `proposal/GLOSSARY_seed.md`（从 S02 自动提取的符号、术语与统计单位初始定义）
- [ ] `experiment/EXPERIMENT_TRACKER.md`（动态实验进度看板）与 `experiment/EXPERIMENT_LOG.md`（永久实验记录账本）

### 第 2 步：接入 `t3-agent-workflow-template`
在**同一研究项目根目录**拉取实验协作模板（允许覆盖 Stage 1 的轻量 `AGENTS.md`，原方案规则完整保存在 `PROPOSAL_WORKFLOW.md` 与 `.proposal-kit/` 中）：

```powershell
$tmp = Join-Path $env:TEMP "t3-workflow-tmp"
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
git -c core.longpaths=true clone --depth 1 https://github.com/siyang190324/t3-agent-workflow-template.git $tmp
Copy-Item "$tmp\AGENTS.md", "$tmp\GEMINI.md" -Destination . -Force
Copy-Item "$tmp\.agents" -Destination . -Recurse -Force
Remove-Item -Recurse -Force $tmp
python .agents\scripts\check_workflow_consistency.py --strict-crlf
```

并在 T3 Code 中将该项目的默认模型锁定为激活路由预设对应的 `orchestrator`。

### 第 3 步：上卡前代码逻辑审查、三阶环境体检与 Step 0 / Step 0.5 启动
在新的 T3 Code 线程中给主控模型下达交接首条指令：

> 本项目已完成方案定稿，请读取 `research_design.md` 与 `proposal/handoff_to_t3.json`，严格按 `GEMINI.md` 的 L0/L1/L2 风险分层与 Pre-Flight 门禁推进，并遵守以下三项核心执行纪律：
> 1. **上卡前跨模型代码逻辑审查**：L0/L1/L2 核心训练与评测代码通过离线夹具单测后、**正式烧卡前**，委派异构只读模型对照 `research_design.md` 审查方法忠实度、超参透传、防泄漏与**真实 Ground Truth 评测**（`CRITICAL` 项最多修 2 轮，清零再上卡）；
> 2. **三阶环境验证 + 2 补丁 2 重写 Debug 纪律**：依赖按有序 `pip_phases` 安装并走三阶验证（Import → Kernel-dispatch Witness → 新装/大改时 Agent-follows-doc）；代码报错最多 2 次定向补丁（第 2 次可拉异构模型只读诊断）→ 仍败则删临时脚本干净重写（最多 2 次，禁删方案/进度表/已有数据），环境前置错连续 2 次无进展直接上报禁改训练脚本；
> 3. **优先推进 Step 0（基础管线与基线校准）与 Step 0.5（小样本摸底探针）**，实时更新 `experiment/EXPERIMENT_TRACKER.md` 与 `experiment/EXPERIMENT_LOG.md`，未通过 Step 0.5 人工拍板前不启动全量算力任务。

### 第 4 步：放量阶段的声明式队列调度与双层监控分工
Step 0.5 获批进入全量实验（Round 1 / Round 2）后，按任务规模与监控层级分工执行：
1. **按任务规模路由**：`≤ 5` 个独立任务走 `detached_runner.py` + `exp_daemon.py` 托管；**`≥ 10` 个任务（多 seed / 网格扫描）或含跨阶段依赖（如主模型→修复/蒸馏）**，使用远端声明式多波次队列调度器（manifest 展开、`depends_on` 依赖、`memory.used < 500 MiB` 防同卡重叠、按预期产物文件判完成、自动清理僵尸会话、CUDA OOM 退避换卡重试超限标 `stuck`、`queue_state.json` 崩溃幂等续跑）；
2. **双层监控互补**：
   - **Layer 1（进程与资源健康 — 零 LLM，60s 级）**：守护进程检查进程存活、GPU 利用率 `<5%` 空转、下载停滞与磁盘水位；
   - **Layer 2（训练质量巡检 — 指数退避 `10 → 20 → 30 → 60 min`）**：训练跑稳后按退避间隔读 W&B 或日志尾部，遇 NaN/持续发散/显著劣于基线直接止损；**仅当趋势模糊（平台期或震荡难判）时**按需单次唤醒异构模型裁决 `STOP / CONTINUE / WAIT`；
3. **实时双向更新进度活文档**：每批波次状态变动立即更新 `experiment/EXPERIMENT_TRACKER.md`，每个实验完成或止损立即追加记录至 `experiment/EXPERIMENT_LOG.md`。

### 第 5 步：实验中动态修订方案的反向同步契约（`v1.0 → v1.x`）
真实科研中，Step 0.5 摸底探针或前期实验经常发现地板效应、模型架构特性或意外现象，需要修订后续实验。此时遵守以下规则：
1. **单节修订仍复用本工作流**：针对需要大改的某个实验阶段，主控可重新触发 `PROPOSAL_WORKFLOW.md` 的**单节 ≤ 2 轮跨模型只读审稿**流程，在 `proposal/reviews/` 记录新版本审稿结论，再由主控更新 `research_design.md`（升级版本号 `v1.1 / v1.2`）并保留历史口径边界说明；
2. **双向同步人读总览**：方案版本升级后，主控必须同步更新根目录 `研究设计总览.md`、`proposal/handoff_to_t3.json` 与 `proposal/GLOSSARY_seed.md`，确保人工检阅视图、实验执行文档与下游交接始终同源；
3. **禁止执行子 Agent 改动方案文档**：仍严格遵循 `t3-agent-workflow-template` 的 `AGENTS.md` 第 1 节，代码执行子 Agent 仅可按主控指定做只读审计，严禁直接编辑 `research_design.md` 或 `研究设计总览.md`。

---

## 3. Stage 2 → Stage 3 无缝交接规程（Experiment → Paper Writing）

当核心实验（P0/P1/P2）收割验收完毕并产出统一权威统计账本后，进入论文写作阶段：

### 第 1 步：生成单一权威统计账本
由 Stage 2 的实验执行模型生成 `analysis/` 下的单一权威统计账本（如 `analysis/master_ledger.json` 与 `analysis/master_summary.md`），并与 `research_design.md` 的 S03 实验产出 JSON 清单逐一核对校验和与口径一致性。

### 第 2 步：双仓隔离接入 `paper-writing-kit`
在论文目录（建议独立 Git 仓库，避免与实验代码历史混杂）按 `paper-writing-kit` 规范初始化：

```bash
git remote add kit https://github.com/siyang190324/paper-writing-kit.git
git remote set-url --push kit DISABLED
git fetch kit
git checkout kit/main -- AGENTS.md paper-agents.yaml GLOSSARY.md README.md
```

并将 `/AGENTS.md`、`/paper-agents.yaml`、`/paper-agents.local.yaml`、`/*.local.yaml`、`/GLOSSARY.md`、`/README.md` 写入论文仓库的 `.git/info/exclude`。

### 第 3 步：无缝迁移术语表与写作锚点
1. 将研究项目中的 `proposal/GLOSSARY_seed.md` 合并填入论文仓库根目录的 `GLOSSARY.md`（补充实验阶段最终锁定的指标名、数据集名与代码键映射）；
2. 将 `research_design.md` 的 **S01（核心问题与声明边界）、S02（指标与唯一符号）**、`研究设计总览.md`、`proposal/reviews/`（沉淀的审稿质疑）以及 `analysis/` 权威统计账本作为 `coordinator` 与 `manuscript_writer` 的只读输入；
3. 按 `paper-writing-kit` 的三角色分工与第 3–5 节配色/数据图/PPT 原理图规范执行撰稿、图表规划与编译验收。

---

## 4. 全生命周期项目目录参考布局

```text
<ResearchProject>/
├── research_design.md                 # Stage 1 最终 Agent 执行规范（精简 4 节，Stage 2 演进维护至 v1.x）
├── 研究设计总览.md                     # Stage 1 最终人工检阅与决策总览（<=300 行，与前者双向同步）
├── PROPOSAL_WORKFLOW.md               # Stage 1 规则（可写入 .git/info/exclude）
├── RESEARCH_LIFECYCLE.md              # 全生命周期衔接指南（可写入 .git/info/exclude）
├── proposal-models.yaml               # Stage 1 模型列表（可写入 .git/info/exclude）
├── .proposal-kit/                     # Stage 1 模板与工具（与 .agents/ 零冲突）
├── proposal/                          # 本项目方案产物（建议纳入项目 Git 追踪）
│   ├── workflow_state.json            # 方案状态机与每节协商轮次账本
│   ├── 00_intake.md                   # Phase 0 约束与目标澄清
│   ├── 01_literature_ledger.md        # Phase 1 核验文献表
│   ├── 01_feasibility_report.md       # Phase 1 可行性评估报告
│   ├── 02_global_contract.md          # Phase 2 跨节冻结锚点账本
│   ├── sections/                      # Phase 2 逐节独立定稿文件（S01..S04）
│   ├── reviews/                       # Phase 1/2/3 跨模型辩论摘要与原始 traces/（供回溯与 Stage 3 复用）
│   │   └── traces/                    # 逐轮完整原始 Prompt / Response / meta.json
│   ├── handoff_to_t3.json             # 面向 Stage 2 的机器可读交接清单
│   └── GLOSSARY_seed.md               # 面向 Stage 3 的术语表种子
├── GEMINI.md                          # Stage 2 接入 t3-agent-workflow-template 后落盘
├── AGENTS.md                          # Stage 1 为方案入口；Stage 2 切换为 t3 执行契约
├── .agents/                           # Stage 2 t3-agent-workflow-template 工具与预设
├── 远程主机.md                        # Stage 2 远程 GPU 多机表与环境规格/踩坑账本
├── experiment/                        # Stage 2 实验代码与轻资产结果（大权重放远程）
│   ├── EXPERIMENT_TRACKER.md          # 轻量动态实验进度看板（TODO/RUNNING/DONE/STUCK）
│   └── EXPERIMENT_LOG.md              # 永久实验记录账本（结果、复现命令与踩坑备忘）
└── analysis/                          # Stage 2 产出的单一权威统计账本（供 Stage 3 溯源）
```
