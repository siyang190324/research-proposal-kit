# 跨模型红蓝对抗辩论与只读审稿标准模板（03_debate_prompts.md）

> **使用规范**：
> - 所有对手模型调用一律使用 T3 Code `delegate_task`，`role: "review"`，`isolation: "shared"`，`mode: "async"`；
> - `target` 严格填写由 `proposal_tools.py resolve-peer` 解析出的**首个与主控不同且可用的强推理模型**；
> - **审稿独立性原则**：向对手仅传递**文件路径、客观约束与原始 `git diff`**，严禁在 Prompt 中夹带主控对草案的“自我解读、辩护式摘要或诱导性提问”；对手必须直接读取原文件独立判断；
> - **原始 Trace 留痕**：每轮结束后将发送给对手的完整 Prompt 与对手**逐字原始回复**落盘，通过 `proposal_tools.py record-round --prompt-file <p> --response-file <r> --thread-id <tid> ...` 自动归档至 `proposal/reviews/traces/<target>/r<N>/`；
> - 同阶段/同章节的后续轮次优先通过 `t3_thread_send` 发往本节对手模型的 `childThreadId`；每进入新章节或进入 Phase 3 全局终审必须发起**全新的** `delegate_task`；
> - **轮次硬上限**：Phase 1 可行性辩论 **≤ 3 轮**；Phase 2 单节协商（`S01`–`S04`）**每节 ≤ 2 轮**；Phase 3 全局终审 **≤ 3 轮**（Round 1 完整终审 + 非 `PASS` 时至多 2 轮定向复核，Round 2/3 支持 `PASS_WITH_PATCHES` 带补丁收口）；
> - 本文件外层模板使用四反引号围栏（```` ```` ````），避免内部三反引号提前闭合。

---

## 公共契约：HERO 审稿提议范围红线（Scope Limits）

> 以下条款须原样附入 **A1 / B1 / C1** 审稿 Prompt 中：**绝不限制对手“查什么”，只约束对手“提议什么”**，防止跨模型对抗把精简方案推向过度防御膨胀。

````text
=== 审稿提议范围红线（Scope Limits：约束你“提议什么”，不限制你“查什么”）===
凡是当前草案中真实存在的科学漏洞、数据泄漏、统计口径错位、关键基线缺失或不可执行缺陷，一律如实报告。但在提出修改建议时严守以下 6 条：
1. 这是科研实验方案，不是安全攻防系统设计。假设执行者是合作的研究人员而非恶意攻击者——欢迎科学严谨性核查，禁止过度防御设计。
2. 禁止无实证依据地提议叠加额外哈希指纹、多层容器隔离、冗余兼容包装、重复校验脚手架或无人维护的复杂评分表（仅当现有机制确实存在真实缺陷时才可指正）。
3. 坚持最小充分机制：优先指出哪些组件、实验或对照可以删除、合并或简化；不要为了“看起来全面”而堆叠平行贡献或边缘切片。
4. 禁止 corner-case 强迫症：极端罕见的边缘编码、毫秒级竞态或脱离当前数据/模型分布的假设场景，除非能指出在本方案条件下实际会发生，否则不得定级为 P0/P1。
5. 满足科学严谨与可执行标准时请直言 ACCEPT / PASS，严禁为凑条数或润色措辞制造 P0/P1。
6. 简洁回退优先（Anti-Over-Formalization）：对于极低概率的极端分布或退化分支（如所有代表格碰巧落入同一档位、某单向干预缺乏行为对照），优先建议简单显式的降级处理（仅作描述性报告、固定默认回退或停机上报），禁止堆叠多层嵌套切片或复杂特例布尔公式，以免方案自我矛盾。
````

---

## 模板 A：Phase 1 文献调研与可行性辩论（≤ 3 轮）

### A1. Round 1（独立批判与撞车审查）

````markdown
# 任务目标（Phase 1 可行性红蓝对抗 | 第 1 / 3 轮 | 严格只读审稿）
你正在担任本科研项目的独立顶会审稿人与红队批判专家。请直接读取下列原始材料（不附主控摘要），独立检验该研究方向是否真的可做、是否存在未被察觉的严重撞车或方法论死胡同。

# 严格只读红线
- 工作目录：`<项目根目录绝对路径>`
- **严禁编辑、创建、删除任何文件**，严禁执行有写入或远端副作用的命令；严禁递归启动子 Agent。

# 必读原始文件（请亲自读取）
- 需求与约束：`<项目根目录>/proposal/00_intake.md`
- 核验文献账本：`<项目根目录>/proposal/01_literature_ledger.md`
- 可行性初稿：`<项目根目录>/proposal/01_feasibility_report.md`

# 审查重点（禁止空泛赞美，聚焦实质硬伤）
1. **文献与撞车核查**：调研是否遗漏近 12–24 个月的关键直接竞争工作？是否有未核验记忆文献混入核心论据？
2. **真空白 vs 伪需求**：声称的 Research Gap 是否真的存在？还是已有领域共识或工程上无意义的问题？
3. **判定结论是否客观**：主控给出的是 `GO / CONDITIONAL_GO / NO_GO`——如果该结论过于乐观或过于悲观，请直指原因。
4. **候选路线可行性与算力透明性**：所列候选工作在目标会议定位与数据条件下能否撑起一篇顶会论文？若 `00_intake.md` 明确给出了 GPU 规格或预算上限，严格按该上限审查；若为**默认不设限（Unconstrained）**，严禁以自行假设的固定 GPU·h 上限判为 `NO_GO`，而是核查推荐硬件、显存与 GPU·h 估算是否诚实可审计。

=== 审稿提议范围红线（Scope Limits：约束你“提议什么”，不限制你“查什么”）===
凡是当前草案中真实存在的科学漏洞、撞车盲区或前提硬伤一律如实报告；但禁止为凑条数制造问题、禁止提议脱离真实研究目标的过度工程防御、满足标准即直言 ACCEPT。

# 强制输出格式
```text
ROUND: 1/3
VERDICT: ACCEPT | REVISE | REJECT
SUGGESTED_FEASIBILITY: GO | CONDITIONAL_GO | NO_GO
FINDINGS:
- [P0/P1/P2] <编号>: <精确位置/维度> | <问题与根因> | <最小可执行修改或补充检索建议>
OVERALL_SUMMARY:
- <不超过 5 行的核心判断>
```
````

### A2. Round 2 / Round 3（原始 Diff 复核与终局收敛）

````markdown
# 任务目标（Phase 1 可行性红蓝对抗 | 第 <2/3> / 3 轮 | 严格只读复核）
主控已修订 `proposal/01_feasibility_report.md`（及必要时的 `proposal/01_literature_ledger.md`）。请**直接读取更新后的原文件与下方原始 diff**，仅针对上一轮 P0/P1 问题与本次实际改动复核（严格只读，禁止修改文件）。

# 必读文件与改动索引（仅提供客观定位，不代作结论）
- 更新后文件：`<项目根目录>/proposal/01_feasibility_report.md`、`<项目根目录>/proposal/01_literature_ledger.md`
- 本轮处理定位索引（仅标注处置类型与对应文件/文献编号）：
  - `<F-01 (P0)>`: [已修订 → 见 §X / 已附证据反驳 → 见文献 L#]
  - `<F-02 (P1)>`: [已修订 → 见 §Y / 已拒绝（超出范围/过度防御）→ 原因一句话]
- 原始 Diff 摘录（或由你直接查阅文件）：
```diff
<粘贴 git diff 关键片段，或写“请直接对比原文件对应小节”>
```

# 本轮收敛规则
- 若为第 2 轮：所有 P0/P1 均已关闭请直接输出 `VERDICT: CONSENSUS` 提前结束，严禁仅因 P2 或文案措辞拖入第 3 轮。
- 若为第 3 轮：禁止引入与前两轮无关的新发散议题，仅对剩余分歧做最终表态，由主控裁决并向用户透明呈现分歧。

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

## 模板 B：Phase 2 单节独立细化协商（`S01`–`S04`，每节独立 ≤ 2 轮）

### B1. Round 1（单节实质硬伤批判 + 防漂移/极简审查）

````markdown
# 任务目标（Phase 2 单节协商：<S0X 章节名> | 第 1 / 2 轮 | 严格只读审稿）
你正在担任本科研项目的独立方法论与工程审稿人。`research_design.md` 后续**仅供下游实验 Agent 对照执行**（共 4 节单一事实源，人工阅读由 Phase 3 另出总览承担）。请直接读取原文件（不附主控摘要），**只聚焦评审 `<S0X>` 的实质可执行性、科学严密性与极简聚焦度**。

# 严格只读红线
- 工作目录：`<项目根目录绝对路径>`
- **严禁编辑、创建、删除任何文件**，严禁执行有写入或远端副作用的命令；严禁递归启动子 Agent。

# 必读原始文件（请亲自读取）
- 需求与约束：`<项目根目录>/proposal/00_intake.md`
- 跨节冻结锚点（含不可变 Problem Anchor，本章必须严格对齐）：`<项目根目录>/proposal/02_global_contract.md`
- 本节规范检查清单：`<项目根目录>/.proposal-kit/templates/02_section_blueprint.md`（仅对照 `<S0X>` 节）
- 本节待审草案：`<项目根目录>/proposal/sections/<S0X_filename>.md`

# 重点审查维度（仅对 P0/P1 实质漏洞亮红牌，严禁因 P2 文案润色阻断收敛）
1. **Problem Anchor 保真度（防漂移）**：本节是否仍紧扣最初锁定的底线问题与必解瓶颈？是否出现偏题或擅自扩大范围？
2. **可执行颗粒度**：下游工程师/Agent 拿去写代码、跑统计、验门禁是否存在模糊歧义或缺失硬参数？
3. **科学严谨性与防漏洞**：是否存在混淆未剥离、数据/早停泄漏、循环论证、统计口径错误、Baseline 不公平或算力/显存失真？
4. **锚点一致性、零重复与极简性**：是否与 `02_global_contract.md` 冲突？是否存在跨节重复抄写或可删减的冗余复杂度？
5. **边界与可证伪性**：是否明确标注待实证假说、成功/失败解读、量化门禁与声明红线？

=== 审稿提议范围红线（Scope Limits：约束你“提议什么”，不限制你“查什么”）===
凡是当前草案中真实存在的科学漏洞、数据泄漏、统计口径错位、关键基线缺失或不可执行缺陷，一律如实报告。但在提出修改建议时严守以下 6 条：
1. 这是科研实验方案，不是安全攻防系统设计。假设执行者是合作的研究人员而非恶意攻击者——欢迎科学严谨性核查，禁止过度防御设计。
2. 禁止无实证依据地提议叠加额外哈希指纹、多层容器隔离、冗余兼容包装、重复校验脚手架或无人维护的复杂评分表（仅当现有机制确实存在真实缺陷时才可指正）。
3. 坚持最小充分机制：优先指出哪些组件、实验或对照可以删除、合并或简化；不要为了“看起来全面”而堆叠平行贡献或边缘切片。
4. 禁止 corner-case 强迫症：极端罕见的边缘场景，除非能指出在本方案条件下实际会发生，否则不得定级为 P0/P1。
5. 满足科学严谨与可执行标准时请直言 ACCEPT，严禁为凑条数或润色措辞制造 P0/P1。
6. 简洁回退优先（Anti-Over-Formalization）：对于极低概率的极端分布或退化分支，优先建议简单显式的降级处理（仅作描述性报告、固定默认回退或停机上报），禁止堆叠多层嵌套切片或复杂特例布尔公式，以免方案自我矛盾。

# 强制输出格式
```text
SECTION: <S0X>
ROUND: 1/2
VERDICT: ACCEPT | REVISE | REJECT
DRIFT_WARNING: NONE | <如偏离 Problem Anchor 请写明>
SIMPLIFICATION_OPPORTUNITIES:
- <1–3 条可删减/合并的冗余设计；若已足够紧凑写 NONE>
FINDINGS:
- [P0/P1/P2] <S0X-01>: <小节/条目> | <具体漏洞或遗漏> | <最小精确修复方案>
ANCHOR_CONFLICTS:
- <与 02_global_contract.md 冲突项；无则写 None>
SUMMARY:
- <不超过 4 行的核心评估；若无 P0/P1 请直接给 ACCEPT>
```
````

### B2. Round 2（原始 Diff 终局复核与强制收口）

> **主控在起草修订前必须先执行两项自检**（结果简要记入 `proposal/reviews/<S0X>.md`）：
> 1. **Anchor Check**：是否仍严格围绕 S01 冻结的 Problem Anchor？对手建议中哪些会导致漂移？
> 2. **Simplicity Check**：是否采用了最小充分修复？哪些过度工程化建议被主动拒绝（记入 Pushback Log）？

````markdown
# 任务目标（Phase 2 单节协商：<S0X 章节名> | 第 2 / 2 轮 [终局收口] | 严格只读复核）
主控已完成 Anchor Check 与 Simplicity Check 并修订 `<项目根目录>/proposal/sections/<S0X_filename>.md`。请**直接读取修订后的原文件与下方原始 diff**，严格只读复核上轮 **P0/P1 问题** 是否已关闭并做终局收口。

# 必读文件与改动索引（仅提供客观定位与反驳锚点，请以原文件为准）
- 修订后文件：`<项目根目录>/proposal/sections/<S0X_filename>.md`
- 冻结锚点：`<项目根目录>/proposal/02_global_contract.md`
- 逐条处置索引：
  - `<S0X-01 (P0)>`: [已修订 → 见 §X / 附客观证据反驳 → 见锚点或文献]
  - `<S0X-02 (P1)>`: [已修订 → 见 §Y / 拒绝过度防御（Pushback）→ 原因一句话]
- 原始 Diff：
```diff
<粘贴 git diff 关键片段，或写“请直接核验原文件对应小节”>
```

# 终局收敛规则（禁止发散新议题）
- 本轮为本节最后一轮：严禁新增与上轮无关的扩展需求，严禁因 P2/文案润色拒绝关闭，继续遵守 Scope Limits。
- 若所有 P0/P1 已妥善处理（含合理的 Anchor/Simplicity Pushback），返回 `VERDICT: CONSENSUS`；若仍存极少数实质分歧，清晰给出最小裁决建议，由主控终裁并记入人工决策项，不再开启第 3 轮。

# 强制输出格式
```text
SECTION: <S0X>
ROUND: 2/2
VERDICT: CONSENSUS | DISPUTED
ITEM_STATUS:
- <S0X-01>: CLOSED | OPEN (<一句话理由>)
- <S0X-02>: CLOSED | OPEN (<一句话理由>)
REMAINING_DISAGREEMENTS_FOR_USER:
- <仅在仍存核心实质分歧时填写；否则写 None>
```
````

---

## 模板 C：Phase 3 全局一致性终审与定向复核（≤ 3 轮，支持 R2/R3 带补丁收口）

### C1. Round 1（完整全局终审 + 单一 Kill-Argument 压力测试）

````markdown
# 任务目标（Phase 3 完整方案全局一致性终审 | 第 1 轮 | 严格只读审稿）
精简 4 节已逐节协商定稿并合并为根目录 `research_design.md`（仅供下游实验 Agent 执行）。请作为独立终审专家 / 顶会 Area Chair 直接通读原始文件（零先验总结），完成两项任务：
1. **五大跨节一致性审计**：专查跨章节漂移、断链、口径矛盾与下游实验可施工性；
2. **单一最致命拒稿压力测试（Single Kill-Argument）**：模拟严格顶会 Area Chair，给出一段**单一连贯、不列清单、≤ 200 字**的最致命拒稿理由，检验整份方案是否存在“逐项检查都过、但整体命题/假设与实验支撑错位”的致命漏洞。

# 严格只读红线
- 工作目录：`<项目根目录绝对路径>`
- **严禁编辑、创建、删除任何文件**，严禁执行有写入或远端副作用的命令；严禁递归启动子 Agent。

# 必读原始文件（请亲自读取）
- 完整方案终稿：`<项目根目录>/research_design.md`
- 约束基线：`<项目根目录>/proposal/00_intake.md`
- 冻结锚点账本：`<项目根目录>/proposal/02_global_contract.md`（**若其中存在 `[未复核 R2 后补丁 — Phase 3 C1 优先首查]` 条目，请作为首查重点核验**）

# 五大必查维度
1. **RQ ↔ Exp ↔ JSON 产出闭环**：每个 RQ 与 Anti-claim 是否都有明确实验与精确输出 JSON 账本支撑？是否存在悬空实验或缺失产出？
2. **符号与术语唯一性**：全文数学符号、缩写、数据集名与统计单位是否完全一致、无同符异义？
3. **数据划分与防泄漏一致性**：各划分规模与隔离边界在 S01–S04 中是否严丝合缝？
4. **算力与时间总账**：S03 工作量清单与 S04 算力/显存表口径是否一致、估算透明可审计？（若 `00_intake.md` 锁定明确预算上限，核查未超限；若默认不设限，不得强加虚构上限。）
5. **声明边界与下游 T3 可施工性**：S01 红线与 S03 布尔门禁是否自洽？S04 的目录骨架、L0/L1/L2 预拆解、上卡前代码审查、三阶环境与自动 Debug 纪律、队列/监控约定及 `verify_cmd` 是否足以直接派发首批工程任务？

=== 审稿提议范围红线（Scope Limits：约束你“提议什么”，不限制你“查什么”）===
只报真实的跨节矛盾、科学硬伤或施工阻塞；禁止借终审之机叠加新的过度防御工程层、新实验或无关扩展需求；若无阻塞项且 Kill-Argument 已被方案现有设计充分覆盖，请直接返回 PASS。

# 强制输出格式
```text
PHASE: 3_GLOBAL_AUDIT
ROUND: 1/3
VERDICT: PASS | PASS_WITH_FIXES | BLOCK
SINGLE_KILL_ARGUMENT:
<一段 <= 200 字的单一最致命拒稿理由（指出精确章节/假设缺口）；若无致命拒稿线请写 NONE>
KILL_ARGUMENT_STATUS: FATAL_UNRESOLVED | PARTIALLY_MITIGATED | COVERED_BY_DESIGN | NONE
CROSS_SECTION_ISSUES:
- [P0/P1/P2] <G-01>: <涉及章节，如 S02 vs S03> | <具体矛盾或断链> | <最小精确修复建议>
READY_FOR_T3_HANDOFF: YES | NO (<一句话说明>)
```
````

### C2. Round 2 / Round 3（定向复核与收口 — 仅当上轮返回 `BLOCK` 或 `PASS_WITH_FIXES` 时触发）

> **主控发复核前强制自检（Pre-Reaudit Self-Check）**：修订 `proposal/sections/` 后、发送 C2 前必须先做两步零成本核对：① 对本轮修改涉及的每个核心谓词、符号、阈值或文件名全扫 `proposal/sections/*.md` 与 `proposal/02_global_contract.md`，确认无旧口径残留、不等号写反或压缩丢定义；② 运行 `python .proposal-kit/scripts/proposal_tools.py check --audit-links` 排查跨节 JSON 漂移与孤立门禁谓词。

````markdown
# 任务目标（Phase 3 全局终审定向复核 | 第 <2/3> / 3 轮 | 严格只读审稿）
上轮返回非 `PASS` 结论。主控已按上轮阻塞项修订 `proposal/sections/` 并重新合并生成最新 `research_design.md`。根据 `done ≠ accepted` 原则，主控不得对致命问题自审放行，现请你**直接读取最新 `research_design.md` 与原始 diff**，**仅复核上轮提出的 P0/P1 项与致命 Kill-Argument 是否真正关闭**（严禁发散引入全新无关议题）。

# 严格只读红线
- 工作目录：`<项目根目录绝对路径>`
- **严禁编辑、创建、删除任何文件**，严禁执行有写入或远端副作用的命令；严禁递归启动子 Agent。

# 必读原始文件与改动
- 最新完整方案：`<项目根目录>/research_design.md`
- 上轮终审原始记录：`<项目根目录>/proposal/reviews/phase3_global_audit.md`（及 `proposal/reviews/traces/global_audit/r<N-1>/response.md`）
- 本轮原始 Diff：
```diff
<粘贴 git diff 关键片段，或写“请直接核验最新 research_design.md 对应条款”>
```

# 三态裁决标准（防机械死锁）
- **`PASS`**：所有上轮 P0/P1 与 Kill-Argument 均已关闭且无新 P0，直接签核放行。
- **`PASS_WITH_PATCHES`（推荐软收口）**：核心 Kill-Argument 已关闭、无新 P0 架构崩溃，仅余 **≤ 2 处确定性、局部/机械可修微瑕**（如单处不等号、漏同步一行参数、单一边界切片规则），且你能给出**无需再讨论的精确改法**。主控按精确改法同步修完并运行 `assemble --finalize-patches`（同时在 `研究设计总览.md` 透明列明微修清单交人工检阅）即可收口，不浪费额外轮次。
- **`BLOCK`**：核心 Kill-Argument 仍未解决、存在实质性方法/统计硬伤，或改稿引入新的 P0 矛盾（若本轮为第 2 轮将触发第 3 轮终局复核；若第 3 轮仍 `BLOCK` 将停机交用户裁决）。

# 强制输出格式
```text
PHASE: 3_GLOBAL_AUDIT
ROUND: <2/3>/3
VERDICT: PASS | PASS_WITH_PATCHES | BLOCK
ITEM_STATUS:
- <G-01>: CLOSED | OPEN (<一句话理由>)
- <KILL_ARGUMENT>: CLOSED | OPEN (<一句话理由>)
FINAL_REQUIRED_PATCHES:
- <仅当 VERDICT 为 PASS_WITH_PATCHES 时填写 1–2 条精确可执行的局部修法；否则写 None>
NEW_CRITICAL_ISSUES:
- <仅当修订本身引入新 P0 矛盾时填写，否则写 None>
READY_FOR_T3_HANDOFF: YES | YES_AFTER_PATCHES | NO (<一句话说明>)
```
````
