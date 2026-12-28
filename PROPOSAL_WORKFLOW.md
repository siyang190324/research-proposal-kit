# 论文方案生成工作流核心执行规范（PROPOSAL_WORKFLOW.md）

本文件面向 **T3 Code** 中的主控模型（Orchestrator）与只读对手审稿模型（Peer Reviewer），定义从“用户提出大致研究方向”到“交付面向 Agent 执行的精简权威方案 `research_design.md` + 面向人工检阅与决策的 `研究设计总览.md`”的标准化流程。

> **核心原则**：
> 1. **先证可行，再做细化**：未经真凭实据的文献调研、跨模型辩论与用户确认，绝不跳过直接写完整实验方案。
> 2. **4 节高密度单一事实源，拒绝冗长与跨节重复**：`research_design.md` 后续仅供下游实验 Agent 对照执行，只保留执行所需的硬契约（问题/协议/红线、基准/模型/指标/符号、分阶段实验与门禁、预算/防污染/T3 交接），剥离论文版面规划、长篇效度威胁与审稿 Q&A 等非执行内容。
> 3. **精简轮次，直击硬伤**：Phase 1 可行性辩论 **≤ 3 轮**，Phase 2 每节协商 **≤ 2 轮**（仅 `P0/P1` 实质硬伤可触发第 2 轮，严禁为 `P2`/文案拖轮次），Phase 3 全局终审固定 **1 轮**（全流程最高 12 轮）。
> 4. **人机双文档同源闭环**：在 `research_design.md` 终审通过后，总结生成面向人工检阅决策的 `研究设计总览.md`（≤ 300 行）；用户基于总览提出修改要求时，**双向同步修订**两份文档与下游交接产物，确保零漂移。

---

## 1. 角色分工与对手模型解析规则

### 1.1 双角色严格边界
- **主控模型（Orchestrator，当前会话默认模型）**：
  - 负责用户沟通、外部文献调研、起草各阶段草案、发起跨模型辩论、逐条裁决审稿意见、维护状态机与锚点账本、定稿写入 `research_design.md` / `研究设计总览.md` 及交接 JSON，并响应用户的双向同步修订。
- **对手审稿模型（Peer Reviewer，模型列表中首个与主控不同的可用模型）**：
  - **严格只读角色（`role: "review"`）**：仅负责批判性审查、提出反例/漏洞/缺失基线、核查文献逻辑与统计口径、参与结构化收敛评审。
  - **严禁编辑、创建、删除工作区任何文件**，严禁执行有写入或远端副作用的命令，严禁递归启动子 Agent。

### 1.2 “首个与主控不同的模型”确定性解析协议
每线程首次需要委派对手模型前，必须先调用一次 `orchestrator_capabilities` 核验当前运行主控 `(inheritedProviderInstanceId, inheritedModel)` 与实时可用 Provider 列表，然后按以下优先级确定对手模型（可运行 `python .proposal-kit/scripts/proposal_tools.py resolve-peer` 自动解析）：

1. **优先读取项目模型清单**：读取根目录 `proposal-models.yaml`（若存在同级未入库的 `proposal-models.local.yaml`，以其覆盖项为准）中的有序 `models` 列表。
2. **动态兜底清单**：若清单为空或未匹配，直接按 `orchestrator_capabilities` 返回的 `providers` / `models` 顺序构建候选列表。
3. **过滤与命中规则**（按列表从上到下扫描，取**首个命中项**）：
   - 跳过 `enabled: false` 或在 `orchestrator_capabilities` 中 `canRunChildTask == false`（已禁用）的条目；
   - 跳过与当前主控相同的模型（同 `providerInstanceId` 且同 `model`，或 `model` ID 完全相同）；
   - **跨家族优先开关（默认开启 `prefer_different_family: true`）**：优先跳过与主控同模型家族（如主控为 `gemini-*` 时跳过同族 `gemini-*` 变体）以及标记为 `tier: lightweight` 的纯轻量小模型，命中**首个跨家族强推理模型**；若整个列表无跨家族可用模型，再自动降级命中列表中首个不同模型 ID。
4. **委派工具契约（T3 Code）**：
   - 跨 Provider 或同 Provider 不同模型/参数，**一律使用 `delegate_task`**（禁用原生 `invoke_subagent`），`role: "review"`，`isolation: "shared"`，`mode: "async"`（按返回 `next` 等待自动唤醒，禁止轮询 `task_status` 或用定时器等待）。
   - **同节多轮延续**：同一阶段/同一章节的后续轮次优先通过 `t3_thread_send` 发往本节对手模型的 `childThreadId` 延续辩论语境；若受上下文限制不便续发，可发起新 `delegate_task` 并粘贴上轮紧凑辩论账本。**每进入一个新章节，必须启动全新的 `delegate_task`**，保持上下文纯净无串扰。
   - **异常顺延**：若首选对手模型因限流/宕机/策略误拒（`service_error`）不可用，向用户透明说明并自动顺延至列表中的下一个满足条件的不同模型；严禁静默切回主控自审充数。

---

## 2. 结构化红蓝对抗辩论协议（防客套、防发散、早停收敛）

不同阶段执行差异化轮次上限（具体 Prompt 模板见 `.proposal-kit/templates/03_debate_prompts.md`）：
- **Phase 1（可行性辩论）**：**最多 3 轮**（`max_rounds = 3`，定方向阶段充分排雷）；
- **Phase 2（单节独立细化，`S01`–`S04`）**：**每节最多 2 轮**（`max_rounds = 2`，直击 `P0/P1` 实质硬伤）；
- **Phase 3（全局一致性终审）**：**固定 1 轮**（`max_rounds = 1`）。

| 轮次 | 主控动作 | 对手模型要求 | 终止条件 |
| --- | --- | --- | --- |
| **Round 1（独立红队批判）** | 提交本阶段/本节草案 + 已有冻结锚点（+ Phase 1 核验文献表） | 禁止空泛赞美；强制按严重度逐条列出 `P0（致命漏洞/逻辑硬伤）`、`P1（关键缺口/基线或统计不足）`、`P2（可选优化，不阻断收敛）`，并给出立场：`ACCEPT` / `REVISE` / `REJECT` | 若无任何 `P0/P1` 且立场为 `ACCEPT`，直接达成共识结束（仅耗 1 轮）；**严禁仅因 `P2` 或文案润色拒绝收敛** |
| **Round 2（逐条复核与收口）** | 对每条 `P0/P1` 明确标注 `采纳并修订` 或 `附证据反驳`，更新草案后提交复核 | 仅针对上轮未关闭 `P0/P1` 与修订处复核，逐条表态 `CLOSED` / `OPEN`，给出立场 `CONSENSUS` / `DISPUTED` | **Phase 2 在本轮强制收口**：达成 `CONSENSUS` 直接冻结；若仍存少量分歧，由主控基于证据裁决并将分歧记入人工决策项，不再开启第 3 轮。**Phase 1** 若 `CONSENSUS` 提前结束，仅当仍存核心方向分歧才进入第 3 轮 |
| **Round 3（仅 Phase 1 终局收敛）** | 仅围绕 Round 2 仍 `OPEN` 的可行性分歧补充论据（禁止引入新话题） | 对剩余分歧做最终表态；不再新增无关扩展需求 | 第 3 轮后强制收口，未决分歧写入可行性报告交用户拍板 |

- **辩论留痕**：每轮结束后，主控运行 `proposal_tools.py record-round` 登记轮次（工具硬校验 Phase 1 ≤ 3、Phase 2 ≤ 2、Phase 3 = 1），并在 `proposal/reviews/<stage_or_section>.md` 写入紧凑辩论摘要（供 Stage 3 写论文/Rebuttal 随时回查，不塞进最终 `research_design.md`）。

---

## 3. 四阶段门禁式工作流（Phase 0 → Phase 3）

### Phase 0：需求澄清与约束锁定（Intake & Scope Lock）

**目的**：避免文献调研和实验设计脱离真实投稿目标与硬件算力。

1. 读取用户提出的大致研究方向，先扫描工作区是否已有草稿、参考文档或代码底座。
2. 核查 5 项核心约束：
   - **目标定位**：目标投稿领域/会议期刊档次（如 AI Security / SE / ML / NLP / CV）及研究类型（`empirical` / `method` / `security` / `benchmark`）；
   - **算力与预算上限**：本地/远程 GPU 规格、可接受 GPU 小时数、是否允许/预算多少商业闭源 API。**默认不设限规则**：当用户未主动给出 GPU 规格或算力预算时，须显式记为 `默认不设限（Unconstrained）`，**严禁主控自行编造固定卡型或 GPU·h 硬上限**；后续仍须如实透明估算各路线推荐硬件与 GPU·h 供用户决策；
   - **已有资产**：是否已有现成代码脚手架、远程环境、数据集或前期观察；
   - **文档语言与确认节奏**：默认中文主文档 + 英文学术术语/表头；Phase 2 默认「全节逐一协商完后经 `研究设计总览.md` 统一呈报（`milestone`）」，也可由用户指定「每节确认模式（`per_section`）」；
   - **硬禁忌或范围边界**：明确不想做的方向（如不做新攻击算法、禁 4-bit 量化等）。
3. **轻量问询规则**：若用户初始输入已涵盖关键约束，直接写入 `proposal/00_intake.md` 进入 Phase 1；若缺失会实质影响可行性或方案规模的关键项（如投稿方向），**至多提问 1 轮紧凑问题**（或给出清晰 `[默认假设]` 并注明可随时调整；其中 GPU 规格与算力预算未给出时一律默认为「不设限」）。
4. 若尚未初始化工作区，先运行 `python .proposal-kit/scripts/proposal_tools.py init` 建立目录与状态机。

---

### Phase 1：证据化文献调研与可行性评估（Survey & Feasibility Gate）

**目的**：用真实核验的文献与跨模型辩论，诚实判断“值不值得做、能不能做成、有哪些切入点”。

1. **真凭实据外部调研（禁纯记忆幻觉）**：
   - 必须调用外部检索工具（`search_web` 等）系统检索近 2–3 年（重点近 12 个月）顶会与 arXiv 代表工作、最新主力开源模型与标准基准、主流方法与公认评测协议；特别排查是否存在直接撞车工作。
   - 将核验文献写入 `proposal/01_literature_ledger.md`：每条必含 **作者/年份、题目、发表处或 arXiv ID、核验链接（URL）、核心贡献、与本方向差异/撞车风险、核验状态（`Verified` / `Unverified`）**。
   - **红线**：严禁将 `Unverified` 的模型记忆文献作为判定“可行/不可行”的决定性依据。
2. **主控起草可行性初稿**：初步判定为 `GO`（可做）/ `CONDITIONAL_GO`（有条件可做或建议微调转向）/ `NO_GO`（不建议做；当算力为默认不设限时，严禁以自行假设的 GPU·h 上限判 `NO_GO`）。
3. **跨模型 ≤ 3 轮可行性辩论**：使用 `.proposal-kit/templates/03_debate_prompts.md` 中的**模板 A**开展 ≤ 3 轮只读红蓝对抗。
4. **产出简洁可行性报告并触发【硬门禁 1：用户确认】**：
   - 按 `.proposal-kit/templates/01_feasibility_report.md` 定稿 `proposal/01_feasibility_report.md`（`GO`/`CONDITIONAL_GO` 给出 2–3 条差异化路线与推荐；`NO_GO` 附核验文献根因与替代建议）。
   - **必须停止并向用户汇报报告摘要**，等待用户明确确认路线后，运行 `confirm-feasibility --user-confirmed` 方可进入 Phase 2。

---

### Phase 2：4 节高密度逐节细化与跨模型协商（Section-by-Section Agent Spec）

**硬性禁止**：**严禁一次性起草整份研究方案！** 必须按下方 **4 节单一事实源架构**，一次只聚焦一节，完成“主控精研起草 → 对手模型 **≤ 2 轮** 只读协商 → 冻结本章并更新共享锚点”的闭环。

#### 2.1 精简 4 节架构（仅供 Agent 对照执行，零跨节重复；详见 `.proposal-kit/templates/02_section_blueprint.md`）

| 节号 | 文件名 | 核心内容（单一事实源，严禁跨节重复抄写） | 明确剥离的非执行内容 |
| --- | --- | --- | --- |
| **S01** | `S01_problem_protocol_and_boundaries.md` | 极简动机（3–5 句）、形式化问题定义/威胁模型、RQ1–RQn、核心实验协议与受控变量/对照矩阵（含 `N/A` 边界）、核心机理分析逻辑、分层可证伪判定（Level 0–III）与 3–5 条硬性声明红线 | 不写长篇背景综述、不写论文式卖点修辞、不写外部团队工程建议 |
| **S02** | `S02_benchmarks_models_metrics_glossary.md` | 数据集与防泄漏划分、精确模型 ID 与确定性训练/推理超参、核心/成本指标公式、统计检验与校正界值、**全局唯一数学符号与去工程化术语表**（直连 `GLOSSARY_seed.md`） | 不写论文 9/10 页版面预算、不写论文章节草图与图注排版（留给 Stage 3） |
| **S03** | `S03_phased_experiments_and_gates.md` | **强制前置 Step 0（体检/计时）+ Step 0.5（小样本摸底与人工签核）** → Round 1/2 逐实验卡片（**仅引用 S01/S02 编号与锚点，禁重述公式**）、唯一训练/试验工作量账本、精确输出 JSON 清单与 Go/No-Go 布尔门禁 | 不重复抄写 S01/S02 已定义的数据划分、指标公式与协议细节 |
| **S04** | `S04_budget_engineering_and_t3_handoff.md` | `P0–P3` 优先级与唯一裁减表、显存峰值与算力总账、Top 3–5 回退预案（Plan B）、防静默失效工程底线（哈希/resume/隔离/离线零 torch/纯 LF/零 LLM 守护）、**下游 `t3-agent-workflow-template` 目录骨架、L0/L1/L2 拆解与 `verify_cmd` 契约** | 不写四维效度威胁长文、不写审稿人 Q&A 列表（原审稿批判保留在 `proposal/reviews/` 供 Stage 3 复用） |

> **项目类型适配**：依据 Phase 0 锁定的研究类型（`empirical` / `method` / `security` / `benchmark`），在 `S01`–`S04` 内按 `.proposal-kit/templates/02_section_blueprint.md` 启用对应可选子项（如 `method` 在 S01 补充算法架构与复杂度），4 节主干结构保持固定。

#### 2.2 单节执行循环（对 `S01..S04` 严格重复）
1. **读取约束**：读取 `proposal/00_intake.md`、`proposal/01_feasibility_report.md` 与当前最新的 `proposal/02_global_contract.md`。
2. **主控独立起草**：对照 `.proposal-kit/templates/02_section_blueprint.md` 必填清单，写入 `proposal/sections/<S0X_*.md>`（行文采用紧凑表格、公式与条款清单，杜绝冗余修辞）。
3. **发起独立 ≤ 2 轮跨模型协商**：启动**全新的** `delegate_task`（`role: "review"`，只读），使用 `.proposal-kit/templates/03_debate_prompts.md` 的**模板 B**，聚焦 `P0/P1` 实质硬伤在 ≤ 2 轮内收口。
4. **定稿与锁定锚点**：
   - 将定稿写回 `proposal/sections/<S0X_*.md>`；
   - 将本章冻结锚点追加至 `proposal/02_global_contract.md`；
   - 运行 `proposal_tools.py freeze-section --section <S0X>` 更新状态机，并在 `proposal/reviews/<S0X>.md` 留存辩论摘要。
5. **用户节奏**：若用户指定 `per_section` 模式，每节定稿后简报确认；默认 `milestone` 模式则全部 4 节定稿并完成 Phase 3 后，经 `研究设计总览.md` 一次性呈报用户检阅。

---

### Phase 3：合并定稿、全局终审、人工总览生成与双向同步闭环

**目的**：交付两份同源互补的最终文档——仅供 Agent 执行的 `research_design.md` 与仅供人工检阅拍板的 `研究设计总览.md`，并完成下游交接与用户修改同步。

1. **确定性合并**：运行 `python .proposal-kit/scripts/proposal_tools.py assemble`，将 `S01..S04` 合并为根目录 `research_design.md`（版本号 `v1.0`）。
2. **1 轮跨节全局只读终审**：发起全新只读 `delegate_task`（模板 C），通读 `research_design.md` 专查 5 类跨节问题：
   - **RQ ↔ Exp ↔ JSON 产出闭环**（无悬空 RQ、无孤立实验）；
   - **符号与术语唯一性**（全文无同符异义、统计单位统一）；
   - **数据划分与防泄漏一致性**（S01–S04 隔离口径严丝合缝）；
   - **算力与预算总账一致性**（S03 工作量与 S04 算力/显存表口径统一；若有预算上限验证不超限，若默认不设限验证估算透明可审计）；
   - **声明边界与下游 T3 可施工性**（S01 红线与 S03/S04 布尔门禁、L0/L1/L2 及 `verify_cmd` 一致）。
3. **主控终修与交接导出**：
   - 主控按终审意见修正 `proposal/sections/` 并重新 `assemble`；
   - 运行 `python .proposal-kit/scripts/proposal_tools.py export-handoff --force` 导出 `proposal/handoff_to_t3.json` 与 `proposal/GLOSSARY_seed.md`（从 `S02` 唯一符号术语表自动提取）。
4. **生成面向人工阅读检阅的 `研究设计总览.md`（≤ 300 行）**：
   - 基于终审定稿的 `research_design.md`，严格按照 `.proposal-kit/templates/06_human_overview.md` 在项目根目录生成 **`研究设计总览.md`**；
   - **核心定位**：讲清楚研究方向、科学故事、四大设计支柱、各阶段实验安排、可证伪结果预期、学术红线与**需要人工重点把握的决策清单（D1–Dn）**；**主动略去**底层统计检验 ID、完整公式推导、容器白名单、JSON 字段校验与 CLI 参数等纯 Agent 执行细节，篇幅控制在 **300 行以内**。
5. **确定性全量校验**：
   - 运行 `python .proposal-kit/scripts/proposal_tools.py check --strict`，确认 0 报错 0 告警（同步校验 `research_design.md` 与 `研究设计总览.md` 均存在、无未闭合围栏、无未清理占位符、无明文密钥、`研究设计总览.md` ≤ 300 行）。
6. **触发【硬门禁 2：人工检阅与双向同步修订循环】**：
   - 将 `研究设计总览.md` 作为首选阅读入口呈报给用户（同时附上 `research_design.md` 与交接产物链接），重点高亮人工决策清单。
   - **双向同步修订契约**：若用户在审阅 `研究设计总览.md` 后提出任何修改要求（如调整研究范围、增删模型、更改预算/优先级、调整实验结构）：
     1. 主控先精准修订对应的 `proposal/sections/S0X_*.md` 与 `proposal/02_global_contract.md`（若涉及核心方法论、统计口径或实验结构的重大变更，对受影响节触发 ≤ 1 轮快速只读复核；若属范围/预算/优先级裁减，直接执行修订）；
     2. 重新运行 `assemble`（按需升级版本号如 `v1.1`）、`export-handoff --force` 更新 `research_design.md` 与交接文件；
     3. **同步更新 `研究设计总览.md`**，确保两份文档 100% 同源一致；
     4. 重新运行 `check --strict` 通过后，向用户汇报一份简洁的「**修改对照表**（用户修改要求 → `research_design.md` 同步改动的节与条款 → `研究设计总览.md` 同步改动处）」。
   - 待用户确认 `研究设计总览.md` 无异议后，给出进入 Stage 2（`t3-agent-workflow-template`）的下一步指令。

---

## 4. 硬红线与异常处理

1. **禁止编造文献与数据**：Phase 1 未经检索核验的论文不得作为定论依据；方案中的预期趋势必须显式标注为待实证假说。
2. **严禁越过两道人工门禁**：Phase 1 可行性确认前禁入 Phase 2；Phase 3 必须交付 `研究设计总览.md` 供人工检阅并支持双向同步修订。
3. **严禁单次通写全篇**：Phase 2 必须按 `S01`–`S04` 逐节写入独立文件、逐节协商、逐节冻结。
4. **严禁突破轮次上限**：Phase 1 ≤ 3 轮；Phase 2 每节 ≤ 2 轮；Phase 3 全局终审严格 1 轮（用户双向修订触发的定向复核另计且每节 ≤ 1 轮）。
5. **严禁明文凭据**：任何方案文档、配置文件与脚本中均禁止写入 API Key、Token 或密码。
6. **尊重下游工作流隔离**：本工作流所有脚本与模板位于 `.proposal-kit/`，严禁向 `.agents/scripts/` 或 `.agents/skills/` 写入未在 `t3-agent-workflow-template` 登记的文件。
