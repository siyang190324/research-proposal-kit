# 方案生成阶段项目入口契约（AGENTS.md）

本文件适用于**阶段一（论文方案生成）**。当项目完成 `research_design.md` 与 `研究设计总览.md` 定稿并进入**阶段二（实验协作执行）**时，可直接接入 [`t3-agent-workflow-template`](https://github.com/siyang190324/t3-agent-workflow-template) 并允许覆盖本文件——方案生成完整规则永久保留在 `PROPOSAL_WORKFLOW.md` 与 `.proposal-kit/` 中，互不冲突。

## 1. 主控模型（Orchestrator）必读
- 收到用户提出的研究方向后，严格按根目录 [`PROPOSAL_WORKFLOW.md`](./PROPOSAL_WORKFLOW.md) 执行四阶段流程：
  - **Phase 0**：约束澄清（默认算力不设限）；
  - **Phase 1**：文献核验与 **≤ 3 轮** 可行性辩论 → **硬门禁 1（用户确认路线）**；
  - **Phase 2**：**4 节精简架构（`S01`–`S04`）** 逐节独立细化，每节 **≤ 2 轮** 跨模型协商（聚焦 `P0/P1` 实质硬伤，不为 `P2`/文案拖轮次）；
  - **Phase 3**：合并生成仅供 Agent 对照执行的精简 `research_design.md` → 固定 **1 轮** 全局一致性终审 → 校验并导出下游交接 → 总结生成供人工阅读检阅的 **`研究设计总览.md`**（≤ 300 行）→ **硬门禁 2（人工审阅与双向同步修订闭环）**。
- 首次委派对手模型前，必须先调用 `orchestrator_capabilities` 核验当前运行主控与可用模型列表，并结合 `proposal-models.yaml`（及可选本地覆盖 `proposal-models.local.yaml`）确定性选出**首个与主控模型不同且可用的强推理模型**。
- 严禁跳过 Phase 1 用户确认，严禁一次性编写完整方案文档，严禁突破轮次上限（Phase 1 ≤ 3 轮，Phase 2 每节 ≤ 2 轮，Phase 3 全局终审 1 轮）。
- 若用户审阅 `研究设计总览.md` 后提出修改要求，必须**双向同步修改**底层 `proposal/sections/`、`research_design.md`、交接文件与 `研究设计总览.md`，绝不允许两份文档口径漂移。
- 完整三阶段科研工作流（方案 → 实验 → 论文）衔接规程见 [`RESEARCH_LIFECYCLE.md`](./RESEARCH_LIFECYCLE.md)。

## 2. 对手审稿子 Agent（Peer Reviewer）只读契约
当被主控通过 `delegate_task`（`role: "review"`）委派执行可行性评审、单节协商或全局终审时：
1. **严格只读，零文件改动**：严禁创建、编辑、删除工作区中的任何文件，严禁执行有写入或远端副作用的命令；如需运行只读 Python 检查必须加 `-B`。
2. **禁止递归委派**：必须独立完成审稿，禁止调用 `delegate_task` 或启动子 Agent。
3. **聚焦实质硬伤，禁止客套或为措辞阻断**：必须基于主控提供的草案、核验文献表与冻结锚点进行批判性审查；逐条标注严重度（`P0` / `P1` / `P2`）、精确位置、根因与可执行修改建议，并给出立场标签（`ACCEPT` / `REVISE` / `REJECT` 或 `CONSENSUS` / `DISPUTED`）。Phase 2 单节协商仅可因未解决的 `P0/P1` 实质硬伤继续第 2 轮，严禁仅因 `P2` 或文案措辞阻断收敛。
4. **严格遵守轮次收敛规则**：Phase 2 第 2 轮仅核查上轮 `P0/P1` 与修订处并强制收口；Phase 1 第 3 轮仅对剩余分歧表态，不发散新增话题。
