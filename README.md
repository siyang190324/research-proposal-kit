# research-proposal-kit

面向 **T3 Code** 的**论文方案生成工作流**与**三阶段完整科研工作流衔接套件**。

本仓库与以下两个既有工作流仓库共同组成端到端科研闭环：

1. **阶段一 · 选题调研与方案生成**：`research-proposal-kit`（本仓库）—— 约束澄清 → 证据化文献调研与可行性评估（≤3 轮跨模型辩论）→ 人工确认路线 → **4 节精简架构**逐节独立细化（每节 ≤2 轮，含 HERO 防过度防御约束与原始审稿 Trace 留痕）→ 全局终审 + Kill-Argument（遇 `BLOCK`/`PASS_WITH_FIXES` 须复核，`STALE` 哈希拦截）→ 导出面向 Agent 执行的 `research_design.md`、人工检阅决策的 `研究设计总览.md` 及两份实验进度活文档（`EXPERIMENT_TRACKER.md`、`EXPERIMENT_LOG.md`）。
2. **阶段二 · 实验协作与远程运维**：[`t3-agent-workflow-template`](https://github.com/siyang190324/t3-agent-workflow-template) —— 读取 `research_design.md` 与 `proposal/handoff_to_t3.json`，按 L0/L1/L2 分层编码 → **上卡前跨模型代码逻辑审查** → 三阶环境校验与 **2 补丁+2 重写** Debug 纪律 → 按任务量路由至单批或**声明式多波次队列** + **双层监控**（零 LLM 进程守护 + 指数退避训练质量巡检）并沉淀单一统计账本。
3. **阶段三 · 论文撰写、绘图与投稿**：[`paper-writing-kit`](https://github.com/siyang190324/paper-writing-kit) —— 复用 `proposal/GLOSSARY_seed.md`、`proposal/reviews/` 辩论沉淀与实验阶段统计账本，按三角色分工完成 LaTeX 撰写、统一配色矢量图、元素级 PPT 原理图重绘与编译验收。

```mermaid
flowchart LR
    P0["阶段一: research-proposal-kit<br/>文献与可行性(<=3轮) -> 4节精简协商(<=2轮+HERO) -> 全局终审+Kill-Arg(禁自审放行)"]
    H1["交接产物:<br/>research_design.md & 研究设计总览.md<br/>handoff_to_t3.json & GLOSSARY_seed.md<br/>EXPERIMENT_TRACKER.md & EXPERIMENT_LOG.md"]
    P1["阶段二: t3-agent-workflow-template<br/>上卡前代码审查 -> 三阶环境+2补2重写 -> 多波次队列+双层监控 -> 统计账本"]
    H2["交接产物:<br/>analysis/ 权威统计账本<br/>v1.x 修订版 research_design.md"]
    P2["阶段三: paper-writing-kit<br/>GLOSSARY.md + 矢量图表 + PPT 原理图 + LaTeX 撰稿"]

    P0 --> H1 --> P1 --> H2 --> P2
    P1 -. "实测反馈修订 (Step 0.5 / 新发现)" .-> P0
```

## 目录结构

```text
.
├── README.md                                  # 本文件：总览与快速接入
├── RESEARCH_LIFECYCLE.md                      # 三阶段完整科研工作流全景与衔接契约
├── PROPOSAL_WORKFLOW.md                       # 论文方案生成工作流核心执行规范（Phase 0–3）
├── AGENTS.md                                  # 方案阶段轻量入口（进入实验阶段可被 t3 模板安全覆盖）
├── proposal-models.yaml                       # 有序候选模型列表与对手模型解析规则
├── .gitignore
└── .proposal-kit/                             # 与 t3 模板的 .agents/ 物理隔离，校验 100% 零冲突
    ├── templates/
    │   ├── 00_intake.md                       # Phase 0 约束与定位澄清模板
    │   ├── 01_feasibility_report.md           # Phase 1 文献核验账本与可行性报告模板
    │   ├── 02_section_blueprint.md            # Phase 2 精简 4 节 Agent 执行规格与研究类型适配器
    │   ├── 03_debate_prompts.md               # 跨模型红蓝对抗辩论与只读审稿模板（<=3 / <=2 / <=3 轮）
    │   ├── 04_handoff_to_t3.md                # Phase 2 S04 面向 t3 实验工作流的交接区模板
    │   ├── 05_glossary_seed.md                # Phase 3 面向 paper-writing-kit 的术语表种子模板
    │   ├── 06_human_overview.md               # Phase 3 面向人工阅读检阅的《研究设计总览.md》模板
    │   ├── 07_experiment_tracker.md           # Phase 3 播种的动态实验进度看板模板（EXPERIMENT_TRACKER.md）
    │   └── 08_experiment_log.md               # Phase 3 播种的永久实验记录账本模板（EXPERIMENT_LOG.md）
    └── scripts/
        ├── proposal_tools.py                  # 纯标准库 CLI：初始化/对手解析/状态机/合并/校验/交接导出
        └── test_proposal_tools.py             # 离线单元测试套件
```

## 核心设计特点

- **人机双文档解耦 + 双向同步修订**：
  - `research_design.md` 专为下游实验 Agent 对照执行而精简（**4 节单一事实源**，剥离论文排版草图、效度威胁长文与审稿 Q&A，零跨节重复）；
  - `研究设计总览.md`（≤ 300 行）专为人工快速阅读、把握全局实验安排与拍板核心决策生成；用户提出修改意见后，主控自动双向同步更新两份文档与交接文件。
- **高效低冗余且防膨胀的协商节奏**：Phase 1 可行性辩论 ≤ 3 轮 → 人类确认 → Phase 2 仅 **4 节（`S01`–`S04`）× 每节 ≤ 2 轮**（内嵌 HERO 范围红线 + Anchor/Simplicity Check 防过度防御膨胀，并强制留存原始审稿 Trace）→ Phase 3 全局终审 + Kill-Argument（≤ 3 轮，`done ≠ accepted`，`BLOCK`/`PASS_WITH_FIXES`/`STALE` 均 fail-closed 拦截；Round 2/3 在 Kill-Argument 闭合且仅余局部精确微修时支持 `PASS_WITH_PATCHES` + `assemble --finalize-patches` 带清单收口）。
- **跨模型对手确定性解析**：通过 `proposal-models.yaml`（可按本机需要建立不入库的 `proposal-models.local.yaml`）或 T3 Code `orchestrator_capabilities` 自动挑选**模型列表中首个与当前主控模型不同且可用的强推理模型**；对手模型严格只读，不修改项目文件。
- **共享锚点账本防跨节漂移**：每定稿一节即同步更新 `proposal/02_global_contract.md`，并在全部分节完成后执行 1 轮跨节全局终审与确定性 `check --strict`。
- **与既有工作流零冲突衔接**：所有模板和脚本放在 `.proposal-kit/` 而非 `.agents/`，后续接入 `t3-agent-workflow-template` 并运行 `check_workflow_consistency.py --strict-crlf` 时 **0 报错、0 告警**；自动生成 `handoff_to_t3.json` 与 `GLOSSARY_seed.md`。

## 快速开始

### 1. 在新科研项目中接入方案生成工作流（推荐双仓隔离）

**Windows (PowerShell)：**

```powershell
# 1) 在你的新研究项目根目录中只读接入本 kit（或直接拷贝）
git remote add proposal-kit https://github.com/siyang190324/research-proposal-kit.git
git remote set-url --push proposal-kit DISABLED
git fetch proposal-kit
git checkout proposal-kit/main -- PROPOSAL_WORKFLOW.md RESEARCH_LIFECYCLE.md AGENTS.md proposal-models.yaml .proposal-kit

# 2) （可选）若不想将工作流模板提交到项目仓库，追加至 .git/info/exclude
@(
  "/PROPOSAL_WORKFLOW.md"
  "/RESEARCH_LIFECYCLE.md"
  "/proposal-models.yaml"
  "/proposal-models.local.yaml"
  "/.proposal-kit/"
) | Add-Content .git\info\exclude

# 3) 初始化本项目方案工作区
python .proposal-kit\scripts\proposal_tools.py init --title "你的研究暂定标题" --type security
```

**macOS / Linux (Bash)：**

```bash
git remote add proposal-kit https://github.com/siyang190324/research-proposal-kit.git
git remote set-url --push proposal-kit DISABLED
git fetch proposal-kit
git checkout proposal-kit/main -- PROPOSAL_WORKFLOW.md RESEARCH_LIFECYCLE.md AGENTS.md proposal-models.yaml .proposal-kit
python3 .proposal-kit/scripts/proposal_tools.py init --title "你的研究暂定标题" --type security
```

> 若新项目尚无 Git，可直接克隆本仓库的模板文件拷贝进项目根目录，然后运行 `proposal_tools.py init`。

### 2. 在 T3 Code 中启动方案生成

在 T3 Code 打开项目目录后，直接向主控模型提出你的大致研究方向，例如：

> 请严格按 `PROPOSAL_WORKFLOW.md` 执行论文方案生成工作流。我的大致研究方向是：<描述方向>，目标投稿 <会议/期刊，可选>，现有算力 <可选，未填则默认不设限>。

主控模型将依次推进：
1. **Phase 0**：核对必要约束（缺失则至多问 1 轮紧凑问题）并写入 `proposal/00_intake.md`；
2. **Phase 1**：执行带来源核验的文献调研 → 解析首个不同模型 → 开展 ≤ 3 轮可行性红蓝辩论 → 产出 `proposal/01_feasibility_report.md` 汇报给你确认；
3. **Phase 2**（你确认可做后）：逐节独立细化 `S01`–`S04`，每节与对手模型进行 ≤ 2 轮协商定稿并锁定锚点；
4. **Phase 3**：合并生成 Agent 执行版 `research_design.md` → ≤ 3 轮全局终审 + Kill-Argument（支持 R2/R3 `PASS_WITH_PATCHES` 带补丁收口）→ 导出交接文件 → 总结生成人读版 `研究设计总览.md`（≤ 300 行）并运行 `check --strict` 呈报给你审阅（如你提出修改要求，自动双向同步更新两份文档）。

### 3. 常用工具命令

```powershell
# 查看当前方案生成进度、各节协商轮次与未闭环项
python .proposal-kit/scripts/proposal_tools.py status

# 按配置或 orchestrator_capabilities JSON 解析“首个与主控不同的模型”
python .proposal-kit/scripts/proposal_tools.py resolve-peer --orchestrator-provider antigravity --orchestrator-model gemini-4-carbon

# 合并已定稿的 4 节为根目录 research_design.md
python .proposal-kit/scripts/proposal_tools.py assemble

# 执行确定性完整性、跨节一致性与《研究设计总览.md》校验（可选 --audit-links 启用跨节 JSON/谓词静态核查）
python .proposal-kit/scripts/proposal_tools.py check --strict
python .proposal-kit/scripts/proposal_tools.py check --audit-links

# 如用户在极端场景下明确授权扩展轮次上限，合法记录审计日志
python .proposal-kit/scripts/proposal_tools.py extend-rounds --target global_audit --to 4 --reason "用户授权补充定向复核"

# 导出下游 t3-agent-workflow-template 与 paper-writing-kit 交接产物
python .proposal-kit/scripts/proposal_tools.py export-handoff --force

# 打印接入下游实验工作流 / 论文写作工作流的一键命令指引
python .proposal-kit/scripts/proposal_tools.py bootstrap-downstream --stage experiment
python .proposal-kit/scripts/proposal_tools.py bootstrap-downstream --stage paper
```

详细端到端衔接流程请阅读 [RESEARCH_LIFECYCLE.md](./RESEARCH_LIFECYCLE.md)，方案生成完整规则请阅读 [PROPOSAL_WORKFLOW.md](./PROPOSAL_WORKFLOW.md)。
