# Paper Terminology Glossary (Seed from Stage 1 Proposal)

> **来源**：由 `research-proposal-kit` 在方案定稿阶段（Phase 3）根据 `research_design.md` 的 S02 唯一符号与术语表自动播种生成。  
> **下游衔接**：进入 Stage 3 论文写作时，将本文件合并至论文仓库根目录的 [`paper-writing-kit/GLOSSARY.md`](https://github.com/siyang190324/paper-writing-kit/blob/main/GLOSSARY.md)，并随实验统计账本固化。
> **核心原则**：正文、表格与图标签一律使用规范自然学术英文与统一数学符号，严禁裸露代码变量名或 `snake_case` 内部键。

---

## 1. Core Concepts & Problem Setting

- **`<Core Concept 1>`**: `<简洁学术定义与图表标签>`
  - _Avoid_: `<禁用别名或口语化简称>`
- **`<Baseline / Reference Setup>`**: `<基准设定说明>`
  - _Avoid_: `<禁用替代称谓>`

---

## 2. Core Mathematical Symbols & Statistical Units

所有数学符号首次出现必须给出简洁定义，严禁同一符号在不同章节承载不同含义（需用下标区分）。

| Symbol | Meaning | Scope / Notes |
| --- | --- | --- |
| `<Symbol 1>` | `<数学定义与含义>` | `<适用章节或下标约定>` |
| `<Symbol 2>` | `<数学定义与含义>` | `<适用章节或下标约定>` |

- **Statistical Units**: 全文显式区分并统一使用独立聚类单位（如 `documents` / `pairs` / `articles` / `samples`）与计算调用单位（如 `passes` / `records`），不得混用。

---

## 3. Experimental Factors, Tracks & Metrics

- **Tracks / Benchmarks**: `<规范英文任务轨道与数据集名称>`
  - _Avoid_: `<代码内缩写或易混别名>`
- **Experimental Factors / Conditions**: `<正文与图表统一使用的可读英文条件名>`
  - _Avoid_: `<snake_case 配置键>`
- **Metrics**: `<主指标、净增益指标、预算指标的规范全称与缩写>`
  - _Avoid_: `<内部字段名>`

---

## 4. Code-Key & Internal Tag Mapping Policy

- 正文、表格与图标签中一律禁止直接出现代码变量名、snake_case 键名、斜杠拼接内部 ID 或原始裁判标签。
- 复现必需的原始配置键、样本 ID 映射与脚本参数，在实验阶段汇总至 `analysis/` 统计账本，并在论文补充材料的对应映射表中集中给出一次映射。
