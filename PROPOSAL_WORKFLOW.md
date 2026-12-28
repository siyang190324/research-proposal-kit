# 论文方案生成工作流核心执行规范（PROPOSAL_WORKFLOW.md）

本文件面向 **T3 Code** 中的主控模型（Orchestrator）与只读对手审稿模型（Peer Reviewer），定义从“用户提出大致研究方向”到“交付可直接驱动下游实验工作流的完整研究设计文档 `research_design.md`”的标准化流程。

> **核心原则**：
> 1. **先证可行，再做细化**：未经真凭实据的文献调研、跨模型辩论与用户确认，绝不跳过直接写完整实验方案。
> 2. **逐节深挖，拒绝一步到位**：研究设计文档的每一部分必须单独构思、单独与对手模型协商定稿，避免一次性铺开导致关键细节（统计口径、对照剥离、预算门禁、工程防泄漏）考虑不周。
> 3. **共享锚点，全局终审**：逐节定稿同时维护跨节冻结锚点账本，全部章节完成后再做全局一致性终审，消除跨节漂移。
> 4. **直连下游，无缝交接**：最终产物直接对齐 [`t3-agent-workflow-template`](https://github.com/siyang190324/t3-agent-workflow-template) 的工程执行契约与 [`paper-writing-kit`](https://github.com/siyang190324/paper-writing-kit) 的术语与账本规范。

---

## 1. 角色分工与对手模型解析规则

### 1.1 双角色严格边界
- **主控模型（Orchestrator，当前会话默认模型）**：
  - 负责用户沟通、外部文献调研、起草各阶段草案、发起跨模型辩论、逐条裁决审稿意见、维护状态机与锚点账本、定稿写入所有 Markdown/JSON 文档，并向用户汇报。
- **对手审稿模型（Peer Reviewer，模型列表中首个与主控不同的可用模型）**：
  - **严格只读角色（`role: "review"`）**：仅负责批判性审查、提出反例/漏洞/缺失基线、核查文献逻辑与统计口径、参与 ≤3 轮协商收口。
  - **严禁编辑、创建、删除工作区任何文件**，严禁执行有写入或远端副作用的命令，严禁递归启动子 Agent。

### 1.2 “首个与主控不同的模型”确定性解析协议
每线程首次需要委派对手模型前，必须先调用一次 `orchestrator_capabilities` 核验当前运行主控 `(inheritedProviderInstanceId, inheritedModel)` 与实时可用 Provider 列表，然后按以下优先级确定对手模型（可运行 `python .proposal-kit/scripts/proposal_tools.py resolve-peer` 自动解析）：

1. **优先读取项目模型清单**：读取根目录 `proposal-models.yaml`（若存在同级未入库的 `proposal-models.local.yaml`，以其覆盖项为准）中的有序 `models` 列表。
2. **动态兜底清单**：若清单为空或未匹配，直接按 `orchestrator_capabilities` 返回的 `providers` / `models` 顺序构建候选列表。
3. **过滤与命中规则**（按列表从上到下扫描，取**首个命中项**）：
   - 跳过 `enabled: false` 或在 `orchestrator_capabilities` 中 `canRunChildTask == false`（已禁用）的条目；
   - 跳过与当前主控相同的模型（同 `providerInstanceId` 且同 `model`，或 `model` ID 完全相同）；
   - **跨家族优先开关（默认开启 `prefer_different_family: true`）**：优先跳过与主控同模型家族（如主控为 `gemini-*` 时跳过同族 `gemini-*` 变体）以及标记为 `tier: lightweight` 的纯轻量小模型，命中**首个跨家族强推理模型**，最大化异质审稿视角；若整个列表无跨家族可用模型，再自动降级命中列表中首个不同模型 ID。
4. **委派工具契约（T3 Code）**：
   - 跨 Provider 或同 Provider 不同模型/参数，**一律使用 `delegate_task`**（禁用原生 `invoke_subagent`），`role: "review"`，`isolation: "shared"`，`mode: "async"`（按返回 `next` 等待自动唤醒，禁止轮询 `task_status` 或用定时器等待）。
   - **同节多轮延续**：同一阶段/同一章节的第 2、3 轮协商，优先通过 `t3_thread_send` 发往本节对手模型的 `childThreadId` 延续辩论语境；若平台或上下文限制不便续发，可发起新 `delegate_task` 并粘贴上轮紧凑辩论账本。**每进入一个新章节，必须启动全新的 `delegate_task`**，保持上下文纯净无串扰。
   - **异常顺延**：若首选对手模型因限流/宕机/策略误拒（`service_error`）不可用，向用户透明说明并自动顺延至列表中的下一个满足条件的不同模型；严禁静默切回主控自审充数。

---

## 2. ≤3 轮结构化红蓝对抗辩论协议（防客套、防发散、可早停）

本工作流中所有跨模型交流（Phase 1 可行性判定、Phase 2 每一章节细化）均严格受限于 **最多 3 轮（`max_rounds = 3`）**，统一按以下收口协议执行（具体 Prompt 模板见 `.proposal-kit/templates/03_debate_prompts.md`）：

| 轮次 | 主控动作 | 对手模型要求 | 终止条件 |
| --- | --- | --- | --- |
| **Round 1（独立红队批判）** | 提交本阶段/本节草案 + 已有冻结锚点（+ Phase 1 核验文献表） | 禁止空泛赞美；强制按严重度逐条列出 `P0（致命漏洞/逻辑硬伤）`、`P1（关键缺口/基线或统计不足）`、`P2（优化建议）`，并给出立场：`ACCEPT` / `REVISE` / `REJECT` | 若无任何 `P0/P1` 且立场为 `ACCEPT`，直接达成共识结束（仅耗 1 轮） |
| **Round 2（逐条回应与复核）** | 对每条 `P0/P1` 明确标注 `采纳并修订` 或 `附证据反驳`，更新草案后提交复核 | 仅针对上轮未关闭问题与修订后的新增改动复核，逐条表态 `CLOSED` / `OPEN`，并给出立场 `CONSENSUS` / `DISPUTED` | 若所有 `P0/P1` 均 `CLOSED` 且立场为 `CONSENSUS`，**提前结束**（耗 2 轮） |
| **Round 3（终局收敛与备案）** | 仅围绕 Round 2 仍 `OPEN` 的分歧点给出最终修订或补充论据（禁止引入新话题） | 对剩余分歧做最终表态；不再新增与原议题无关的扩展需求 | 无论是否完全一致，第 3 轮后强制收口：主控基于证据与约束最终裁决，并将**未决分歧写入该节的「风险与待用户确认项」**，绝不掩盖分歧 |

- **辩论留痕**：每轮结束后，主控运行 `proposal_tools.py record-round` 登记轮次（工具硬校验不允许超过 3 轮），并在 `proposal/reviews/<stage_or_section>.md` 写入紧凑辩论摘要（不把冗长原对话贴入最终 `research_design.md`）。

---

## 3. 四阶段门禁式工作流（Phase 0 → Phase 3）

### Phase 0：需求澄清与约束锁定（Intake & Scope Lock）

**目的**：避免文献调研和实验设计脱离真实投稿目标与硬件算力。

1. 读取用户提出的大致研究方向，先扫描工作区是否已有草稿、参考文档或代码底座。
2. 核查 5 项核心约束：
   - **目标定位**：目标投稿领域/会议期刊档次（如 AI Security / SE(ISSTA/ICSE) / ML(NeurIPS/ICLR) / NLP / CV）及研究类型（实证研究 / 方法与系统 / 安全与鲁棒性 / 基准评测）；
   - **算力与预算上限**：本地/远程 GPU 规格、可接受 GPU 小时数、是否允许/预算多少商业闭源 API。**默认不设限规则**：当用户未主动给出 GPU 规格或算力预算时，须显式记为 `默认不设限（Unconstrained）`，**严禁主控自行编造固定卡型或 GPU·h 硬上限**（以免在 Phase 1 辩论中因虚构预算误杀有价值的候选路线）；同时后续仍须如实透明估算各路线所需推荐硬件与 GPU·h，供用户决策；
   - **已有资产**：是否已有现成代码脚手架、远程环境、数据集或前期观察；
   - **文档语言与确认节奏**：默认中文主文档 + 英文学术术语/表头；Phase 2 默认「全节逐一协商完后统一呈报（关键节 S01/S04 可选停顿）」，也可由用户指定「每节确认模式」；
   - **硬禁忌或范围边界**：明确不想做的方向（如不做新攻击算法、禁 4-bit 量化等）。
3. **轻量问询规则**：若用户初始输入已涵盖关键约束，直接写入 `proposal/00_intake.md` 进入 Phase 1；若缺失会实质影响可行性或方案规模的关键项（如投稿方向），**至多提问 1 轮紧凑问题**（或给出清晰 `[默认假设]` 并注明可随时调整；**其中 GPU 规格与算力预算未给出时一律默认为「不设限」，不自行设定固定上限**）。
4. 若尚未初始化工作区，先运行 `python .proposal-kit/scripts/proposal_tools.py init` 建立目录与状态机。

---

### Phase 1：证据化文献调研与可行性评估（Survey & Feasibility Gate）

**目的**：用真实核验的文献与跨模型辩论，诚实判断“值不值得做、能不能做成、有哪些切入点”。

1. **真凭实据外部调研（禁纯记忆幻觉）**：
   - 必须调用外部检索工具（`search_web` 等）系统检索该方向的：
     1. **近 2–3 年（重点近 12 个月）顶会与 arXiv 代表工作**，特别排查“是否存在几乎完全撞车的直接工作”；
     2. **最新主力开源模型与标准基准**（避免沿用过时 2 年以上的旧模型或已被现代大模型免疫的地板数据集）；
     3. **主流方法与公认评测协议/指标**。
   - 将核验到的关键文献写入 `proposal/01_literature_ledger.md`：每条必须包含 **作者/年份、题目、发表处或 arXiv ID、核验链接（URL）、核心贡献、与本方向的差异/撞车风险、核验状态（`Verified` / `Unverified`）**。
   - **红线**：严禁将 `Unverified` 的模型记忆文献作为判定“可行/不可行”的决定性依据。
2. **主控起草可行性初稿**：基于核验文献与 Phase 0 约束，初步判断该方向属于以下三态之一：
   - **`GO`（可做）**：存在明确研究空白与差异化切入点，在用户给定的约束（若算力未指定则为默认不设限，按常规学术/工业实验可执行性判断）与目标定位下可执行；
   - **`CONDITIONAL_GO`（有条件可做 / 建议微调转向）**：原泛方向较拥挤或存在局部撞车，但通过转换研究视角、升级新架构/新协议、收窄威胁模型或聚焦特定空白后具备高价值；
   - **`NO_GO`（不建议做）**：核心问题已被最新文献彻底解决、前提不成立、或在用户**显式指定**的算力/数据约束下根本无法做出可发表贡献（当 GPU 与算力为「默认不设限」时，严禁以自行假设的固定 GPU·h 上限将路线判为 `NO_GO`）。
3. **跨模型 ≤3 轮可行性辩论**：
   - 按第 1.2 节解析对手模型，使用 `.proposal-kit/templates/03_debate_prompts.md` 中的**模板 A（可行性辩论）**，进行 ≤3 轮只读红蓝对抗，重点挑战：撞车风险是否被低估？空白是否真实存在？候选切入点能否打动目标会议审稿人？预估算力与显存核算是否诚实可审计（若用户指定了预算上限，再核查是否超限）？
4. **产出简洁可行性报告并触发【硬门禁 1：用户确认】**：
   - 按 `.proposal-kit/templates/01_feasibility_report.md` 定稿写入 `proposal/01_feasibility_report.md`：
     - 若为 **`GO` / `CONDITIONAL_GO`**：明确给出 **2–3 条差异化候选切入方向**，列出每条路线大致要做的核心工作、关键卖点、主要风险与预估算力，并给出主控推荐路线；
     - 若为 **`NO_GO`**：逐条结合已核验文献（附 URL/arXiv ID）说明不可行根因，并可选提供 1–2 个相邻替代方向。
   - **必须停止并向用户汇报报告摘要**，等待用户明确确认：
     - 确认进入 Phase 2（并选定具体路线与确认节奏）→ 记录状态后进入 Phase 2；
     - 要求补充调研或调整方向 → 回到 Phase 1 补充；
     - 放弃该方向 → 归档结束，及时止损。

---

### Phase 2：逐节独立细化与跨模型协商（Section-by-Section Deep Design）

**硬性禁止**：**严禁一次性起草整份研究方案！** 必须按下方通用模块顺序，**一次只聚焦一个章节**，逐节完成“主控精研起草 → 对手模型 ≤3 轮只读辩论 → 冻结本章并更新共享锚点”的完整闭环。

#### 2.1 通用研究方案 7+1 分节架构（详见 `.proposal-kit/templates/02_section_blueprint.md`）

| 节号 | 文件名 | 核心内容（通用必填） | 参考范本提炼要点 |
| --- | --- | --- | --- |
| **S01** | `S01_narrative_and_rqs.md` | 研究动机与核心盲区、目标定位、形式化问题定义/威胁模型、RQ1–RQn 清单、整体研究逻辑图（Mermaid）、分层结论声明边界（Level I/II/III） | 明确不包装虚假卖点；预置降级结论层次防止预设叙事破产 |
| **S02** | `S02_methodology_and_variables.md` | 核心方法论/实验范式协议、自变量与正交控制变量、混淆变量剥离对照组（如 OCR/版面/Null 对照）、方法与 Baseline 矩阵（明确 `N/A` 边界不强行改造） | 明确比较轴与可控自变量；标注哪些旧方法因地板效应淘汰、哪些跨范式不强行迁移 |
| **S03** | `S03_benchmarks_models_metrics.md` | 数据集选型与防泄漏划分（`dev` / `eval` / `external confirmation`）、被测模型梯度（首轮单主力最新开源 → 多架构 → 闭源）、核心/辅助/预算指标公式、统计检验与预注册边界 | 明确最新主力开源模型与关闭思考链等确定性设置；明确主检验与多重校正、算力双口径（步数 vs `device_seconds`/查询数） |
| **S04** | `S04_phased_experiments.md` | 分阶段详细实验路线：**强制前置 Step 0（基础校准/渲染或基线准入）+ Step 0.5（低成本小样本摸底探针与人工拍板关口）** → 核心主实验 → 深度消融/扫描 → 泛化扩展；每步含固定条件、变量矩阵、预算与量化门禁 | 两份参考范本共同验证过的黄金实践：先标定与摸底再放量，杜绝白烧算力撞地板 |
| **S05** | `S05_mechanism_and_implications.md` | 深度归因/机理分析（回答 "Why"：表示分析/因果干预/反事实分解）+ 轻量防御或工程测试启示（回答 "So What"）+ 严格声明边界（不宣称清单） | 不止于跑表；配对反事实与阴性对照防循环论证 |
| **S06** | `S06_schedule_budget_engineering.md` | `P0 → P1 → P2 → P3` 优先级排期、GPU 小时/API/显存总账、防静默失效与防污染工程契约（缓存隔离、随机种子、断点续跑、离线脚本零重依赖、大权重放远程）、失败回退预案 | 直接对齐 `t3-agent-workflow-template` 工程底线与 Pre-Flight 规范 |
| **S07** | `S07_paper_blueprint_and_glossary.md` | 目标会议标准章节结构、核心主图/主表与实验产出的 1-to-1 映射清单、初始术语表/数学符号与统计单位草案（去工程化） | 直接对齐 `paper-writing-kit` 的 `GLOSSARY.md` 与单一统计账本规范 |
| **S08** | `S08_threats_and_t3_handoff.md` | 效度威胁（Internal/External/Construct/Conclusion）、审稿人预判尖锐 Q&A 与应对预案、**下游 `t3-agent-workflow-template` 结构化交接区（L0/L1/L2 预拆解与 Step 0 首单契约）** | 将辩论中挖掘的潜在审稿质疑资产化，并打通到实验阶段第一张派单 |

> **项目类型适配**：依据 Phase 0 锁定的研究类型（`empirical` / `method` / `security` / `benchmark`），每节可按 `.proposal-kit/templates/02_section_blueprint.md` 启用或裁剪对应可选子项（例如纯方法论文在 S02 强调算法架构与复杂度分析，安全论文强调威胁模型与防御闭环），但 8 节主干结构保持完整，确保无系统性遗漏。

#### 2.2 单节执行循环（对每节 `S01..S08` 严格重复）
1. **读取约束**：读取 `proposal/00_intake.md`、`proposal/01_feasibility_report.md` 与当前最新的 `proposal/02_global_contract.md`（冻结锚点账本）。
2. **主控独立起草**：对照 `.proposal-kit/templates/02_section_blueprint.md` 中该节的**必填检查清单**，将本章深度草案写入 `proposal/sections/<section_file>.md`。
3. **发起独立 ≤3 轮跨模型协商**：启动一个**全新的** `delegate_task`（`role: "review"`，只读），使用 `.proposal-kit/templates/03_debate_prompts.md` 的**模板 B（单节协商）**，执行第 2 节的 ≤3 轮收口协议。
4. **定稿与锁定锚点**：
   - 将协商定稿写回 `proposal/sections/<section_file>.md`；
   - 更新 `proposal/02_global_contract.md`，把本章新冻结的锚点（如 RQ 列表、数据集与样本量、模型 ID、符号定义、实验编号、门禁阈值、算力配额）追加固化，供后续章节只读遵守；
   - 运行 `proposal_tools.py freeze-section --section <S0X>` 更新状态机，并在 `proposal/reviews/<S0X>.md` 留存辩论摘要。
5. **上下文保护与用户节奏**：
   - 若用户选择了「逐节确认模式」，或刚完成战略核心节（`S01` / `S04`），简短向用户汇报定稿要点与任何未决分歧，待确认后继续；
   - 若当前线程上下文明显膨胀（例如完成 3–4 节后接近 ~100 items），主控主动提示用户可在状态机已落盘的前提下新开线程或 `/compact` 无损续跑下一节。

---

### Phase 3：合并定稿、全局一致性终审与下游交接（Global Audit & Handoff）

**目的**：消除逐节独立构思可能遗留的跨节漂移，并生成可直接驱动下游实验与写作的交付包。

1. **确定性合并**：运行 `python .proposal-kit/scripts/proposal_tools.py assemble`，将 `S01..S08` 自动合成为项目根目录的 `research_design.md`（带统一文档头、版本号 `v1.0` 与目录元信息）。
2. **1 轮跨节全局只读终审**：发起全新只读 `delegate_task`（使用 `.proposal-kit/templates/03_debate_prompts.md` 的**模板 C：全局终审**），要求对手模型通读完整 `research_design.md`，专查 6 类跨节问题：
   - **RQ ↔ Exp ↔ 图表闭环**：是否存在悬空 RQ、无对应 RQ 的冗余实验、或图表缺数据来源；
   - **符号与术语唯一性**：同一数学符号/缩写是否在全文含义一致、统计单位不混用；
   - **数据划分与防泄漏一致性**：`dev`/`eval`/`test` 规模与隔离规则在 S03/S04/S05 中是否完全吻合；
   - **算力与预算总账**：若 `00_intake.md` 锁定了明确预算上限，核查 S04 全部实验之和是否未超出该上限；若为「默认不设限」，核查 S04 与 S06 的 GPU·h / 显存需求核算是否口径一致、诚实可审计并明确给出推荐硬件配置；
   - **声明边界自洽**：S01/S05/S07 中的贡献表述是否越过实验所能支撑的因果强度；
   - **下游可施工性**：S08 给出的 L0/L1/L2 模块划分与 Step 0/0.5 门禁是否足够清晰，可供 `t3-agent-workflow-template` 直接派单。
3. **主控终修与确定性校验**：
   - 主控依据终审意见修正 `proposal/sections/` 对应章节并重新 `assemble`；
   - 运行 `python .proposal-kit/scripts/proposal_tools.py check` 验证全部确定性门禁通过（零缺失节、每节协商轮次 ≤3、无未清理 `TODO`/`TBD` 占位符、RQ↔Exp 引用闭环、核验文献非空、下游交接字段齐全）。
4. **导出下游交接产物**：
   - 运行 `python .proposal-kit/scripts/proposal_tools.py export-handoff` 生成/校验：
     - `proposal/handoff_to_t3.json`（供 `t3-agent-workflow-template` 直接承接 Stage 2）；
     - `proposal/GLOSSARY_seed.md`（供 `paper-writing-kit` 直接承接 Stage 3）。
5. **最终交付汇报**：向用户呈交 `research_design.md` 及交接产物清单，重点列出所有需用户最终拍板的未决分歧项，并给出进入 Stage 2 实验工作流的下一步指令。

---

## 4. 硬红线与异常处理

1. **禁止编造文献与数据**：Phase 1 未经检索核验的论文不得作为定论依据；方案中的预期趋势必须明确标注为“待实证假设（Hypothesis）”，不得伪装为已测实证结果。
2. **严禁越过用户确认**：Phase 1 可行性报告完成后，必须等待用户确认再进入 Phase 2。
3. **严禁单次通写全篇**：Phase 2 必须逐节写入独立文件、逐节协商、逐节冻结；`proposal_tools.py check` 会校验每节是否存在独立文件与有效状态记录。
4. **严禁突破轮次上限**：Phase 1 与 Phase 2 每节跨模型交流严格 `≤ 3` 轮；Phase 3 全局终审严格 `1` 轮。
5. **严禁明文凭据**：任何方案文档、配置文件与脚本中均禁止写入 API Key、Token 或密码。
6. **尊重下游工作流隔离**：本工作流所有脚本与模板位于 `.proposal-kit/`，严禁向 `.agents/scripts/` 或 `.agents/skills/` 写入未在 `t3-agent-workflow-template` 登记的文件。
