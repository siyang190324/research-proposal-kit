# 跨模型红蓝对抗辩论与只读审稿标准模板（03_debate_prompts.md）

> **使用规范**：
> - 所有对手模型调用一律使用 T3 Code `delegate_task`，`role: "review"`，`isolation: "shared"`，`mode: "async"`；
> - `target` 严格填写由 `proposal_tools.py resolve-peer` 解析出的**首个与主控不同且可用的强推理模型**；
> - 同阶段/同章节的第 2、3 轮优先通过 `t3_thread_send` 发往本节对手模型的 `childThreadId`；每进入新章节必须发起**全新的** `delegate_task`；
> - 本文件外层模板使用四反引号围栏（```` ```` ````），避免内部三反引号提前闭合。

---

## 模板 A：Phase 1 文献调研与可行性辩论（≤ 3 轮）

### A1. Round 1（独立批判与撞车审查）

````markdown
# 任务目标（Phase 1 可行性红蓝对抗 | 第 1 / 3 轮 | 严格只读审稿）
你正在担任本科研项目的独立顶会审稿人与红队批判专家。请审阅主控模型起草的文献调研账本与可行性初判，独立检验该研究方向是否真的可做、是否存在未被察觉的严重撞车或方法论死胡同。

# 严格只读红线
- 工作目录：`<项目根目录绝对路径>`
- **严禁编辑、创建、删除任何文件**，严禁执行有写入或远端副作用的命令；严禁递归启动子 Agent。

# 必读材料
- 需求与约束：`<项目根目录>/proposal/00_intake.md`
- 核验文献账本：`<项目根目录>/proposal/01_literature_ledger.md`
- 可行性初稿：`<项目根目录>/proposal/01_feasibility_report.md`

# 审查重点（禁止空泛赞美，必须带着“拒稿审稿人”的眼光挑刺）
1. **文献与撞车核查**：调研是否遗漏近 12–24 个月的关键直接竞争工作？是否有未核验记忆文献混入核心论据？
2. **真空白 vs 伪需求**：声称的 Research Gap 是否真的存在？还是已有领域共识或工程上无意义的问题？
3. **判定结论是否客观**：主控给出的是 `GO / CONDITIONAL_GO / NO_GO`——如果该结论过于乐观（应降级或拒做）或过于悲观（存在明显可行的差异化切入点），请直指原因。
4. **候选路线可行性**：所列候选工作在给定算力、数据与目标会议定位下是否能撑起一篇顶会论文？哪些旧模型/旧基准存在明显过时或地板效应？

# 强制输出格式
```text
ROUND: 1/3
VERDICT: ACCEPT | REVISE | REJECT
SUGGESTED_FEASIBILITY: GO | CONDITIONAL_GO | NO_GO
FINDINGS:
- [P0/P1/P2] <编号>: <精确位置/维度> | <问题与根因> | <可执行修改或补充检索建议>
OVERALL_SUMMARY:
- <不超过 5 行的核心判断>
```
````

### A2. Round 2 / Round 3（逐条回应复核与终局收敛）

````markdown
# 任务目标（Phase 1 可行性红蓝对抗 | 第 <2/3> / 3 轮 | 严格只读复核）
主控已根据上一轮批判修订了 `proposal/01_feasibility_report.md`（及必要时的补充检索 `proposal/01_literature_ledger.md`）。请**仅针对上一轮提出的 P0/P1 问题与本次修订内容**进行复核（严格只读，禁止修改文件）。

# 主控逐条回应账本
- `<F-01 (P0)>`：[已采纳修订 / 附证据反驳] `<具体改了哪里或反驳依据>`
- `<F-02 (P1)>`：[已采纳修订 / 附证据反驳] `<具体改了哪里或反驳依据>`

# 本轮收敛规则
- 若为第 2 轮：所有 P0/P1 均已解决请直接输出 `VERDICT: CONSENSUS` 提前结束，勿强行凑满 3 轮。
- 若为第 3 轮：禁止引入与前两轮无关的新发散议题，仅对尚未关闭的剩余分歧做最终表态，由主控裁决并向用户透明呈现分歧。

# 强制输出格式
```text
ROUND: <2/3>/3
VERDICT: CONSENSUS | DISPUTED
ITEM_STATUS:
- <F-01>: CLOSED | OPEN (<一句话理由>)
- <F-02>: CLOSED | OPEN (<一句话理由>)
NEW_CRITICAL_ISSUES:
- <仅当修订本身引入新 P0 硬伤时填写，第 3 轮必须写 None>
FINAL_NOTE:
- <若仍存在未决分歧，简述最值得用户拍板权衡的核心取舍>
```
````

---

## 模板 B：Phase 2 单节独立细化协商（每节独立 ≤ 3 轮）

### B1. Round 1（单节深度批判）

````markdown
# 任务目标（Phase 2 单节协商：<S0X 章节名> | 第 1 / 3 轮 | 严格只读审稿）
你正在担任本科研项目的独立方法论与实验设计审稿人。我们正在逐节打磨完整研究方案，**本轮只聚焦评审 `<S0X>` 这一节的深度与细节严密性**，避免一次性通盘考虑导致的遗漏。

# 严格只读红线
- 工作目录：`<项目根目录绝对路径>`
- **严禁编辑、创建、删除任何文件**，严禁执行有写入或远端副作用的命令；严禁递归启动子 Agent。

# 必读材料
- 需求与约束：`<项目根目录>/proposal/00_intake.md`
- 跨节冻结锚点（只读基线，本章必须严格对齐）：`<项目根目录>/proposal/02_global_contract.md`
- 本节规范检查清单：`<项目根目录>/.proposal-kit/templates/02_section_blueprint.md`（仅对照 `<S0X>` 节）
- 本节待审草案：`<项目根目录>/proposal/sections/<S0X_filename>.md`

# 重点审查维度
1. **必填项与细节颗粒度**：是否达到“下游工程师拿去就能直接写代码/跑实验、不留模糊歧义”的清晰度？
2. **科学严谨性与防漏洞**：是否存在混淆变量未剥离、数据/早停泄漏、循环论证、统计口径不当、Baseline 过时/不公平或超算力预算？
3. **与已冻结锚点的一致性**：本节的 RQ、符号、数据集、模型、指标或实验编号是否与 `02_global_contract.md` 冲突？
4. **边界与可证伪性**：是否明确标注了待实证假说、量化门禁（Go/No-Go）以及不越界的声明边界？

# 强制输出格式
```text
SECTION: <S0X>
ROUND: 1/3
VERDICT: ACCEPT | REVISE | REJECT
FINDINGS:
- [P0/P1/P2] <S0X-01>: <小节/条目> | <具体漏洞或遗漏> | <精确修复方案>
ANCHOR_CONFLICTS:
- <与 02_global_contract.md 冲突项；无则写 None>
SUMMARY:
- <不超过 4 行的核心评估>
```
````

### B2. Round 2 / Round 3（单节收敛复核）

````markdown
# 任务目标（Phase 2 单节协商：<S0X 章节名> | 第 <2/3> / 3 轮 | 严格只读复核）
主控已修订 `<项目根目录>/proposal/sections/<S0X_filename>.md`。请严格只读复核上轮问题是否全部妥善关闭。

# 主控逐条回应账本
- `<S0X-01 (P0)>`：[已采纳修订 / 附证据反驳] `<具体改动或反驳理由>`
- `<S0X-02 (P1)>`：[已采纳修订 / 附证据反驳] `<具体改动或反驳理由>`

# 本轮收敛规则
- 第 2 轮若所有 P0/P1 已妥善处理，直接返回 `VERDICT: CONSENSUS` 提前结束。
- 第 3 轮仅围绕剩余 `OPEN` 项做终局表态，严禁引入全新发散需求；未决分歧将由主控裁决并原样记入本节的风险/待确认区。

# 强制输出格式
```text
SECTION: <S0X>
ROUND: <2/3>/3
VERDICT: CONSENSUS | DISPUTED
ITEM_STATUS:
- <S0X-01>: CLOSED | OPEN (<理由>)
- <S0X-02>: CLOSED | OPEN (<理由>)
REMAINING_DISAGREEMENTS_FOR_USER:
- <仅在仍存核心分歧时填写；否则写 None>
```
````

---

## 模板 C：Phase 3 全局一致性只读终审（固定 1 轮）

````markdown
# 任务目标（Phase 3 完整方案全局一致性终审 | 固定 1 轮 | 严格只读审稿）
所有章节已逐节协商定稿并合并为根目录 `research_design.md`。请作为独立 Area Chair / 终审专家通读全文，**专查跨章节漂移、断链、口径矛盾与下游实验可施工性**。

# 严格只读红线
- 工作目录：`<项目根目录绝对路径>`
- **严禁编辑、创建、删除任何文件**，严禁执行有写入或远端副作用的命令；严禁递归启动子 Agent。

# 必读材料
- 完整方案终稿：`<项目根目录>/research_design.md`
- 约束基线：`<项目根目录>/proposal/00_intake.md`
- 冻结锚点账本：`<项目根目录>/proposal/02_global_contract.md`

# 六大必查维度
1. **RQ ↔ Exp ↔ 图表闭环**：每个 RQ 是否都有明确实验与主图/主表支撑？是否存在悬空实验或无数据源图表？
2. **符号与术语唯一性**：全文数学符号、缩写、数据集名与统计单位是否完全一致、无同符异义？
3. **数据划分与防泄漏一致性**：`dev / eval / external` 规模与隔离边界在 S03/S04/S05 中是否严丝合缝？
4. **算力与时间总账**：S04 全部实验之和是否真实落在 S06 与 `00_intake.md` 的 GPU/API 预算之内？
5. **声明边界自洽**：S01 叙事与 S07 论文大纲中的贡献声明是否严格遵守 S05 的“不宣称清单”？
6. **下游 `t3-agent-workflow-template` 可施工性**：S08 的目录骨架、L0/L1/L2 预拆解、Step 0/0.5 启动门禁与 `verify_cmd` 是否足以直接派发第一批工程任务？

# 强制输出格式
```text
PHASE: 3_GLOBAL_AUDIT
VERDICT: PASS | PASS_WITH_FIXES | BLOCK
CROSS_SECTION_ISSUES:
- [P0/P1/P2] <G-01>: <涉及章节，如 S03 vs S04> | <具体矛盾或断链> | <精确修复建议>
READY_FOR_T3_HANDOFF: YES | NO (<一句话说明>)
```
````
