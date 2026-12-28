# Experiment Tracker（动态实验进度看板）

> **项目**：`<PROJECT_TITLE>`  
> **定位**：面向执行调度的轻量进度活文档，随时反映“还剩什么没跑、谁在跑、谁卡住了”。  
> **与 `EXPERIMENT_LOG.md` 分工**：本文件只管**实时执行状态**；每次实验结束后的完整指标、配置与复现命令永久记录在 [`EXPERIMENT_LOG.md`](./EXPERIMENT_LOG.md)。  
> **状态取值**：`TODO` ｜ `RUNNING` ｜ `DONE` ｜ `FAILED_OOM` ｜ `STUCK` ｜ `SKIPPED`

## 当前进度摘要
- **当前阶段**：`Pre-Flight / Step 0`
- **最近更新时间**：`<YYYY-MM-DD HH:mm>`
- **在途远程任务 / 队列状态**：`无（若有请写主机、GPU、会话或 queue_state.json 路径）`
- **下一步行动**：`完成离线夹具单测与上卡前跨模型代码逻辑审查，再启动 Step 0`

## 实验运行清单

| Run ID | 阶段 | 对应 RQ / 目的 | 系统 / 变体与关键配置 | 数据集 / Split | 优先级 | 状态 | 核心指标速览 | 备注 / 产物路径 |
| --- | --- | --- | --- | --- | :---: | :---: | --- | --- |
| `R000` | `Step 0` | 环境三阶体检 + 基线校准 | `baseline / clean` | `dev / calibration` | `P0` | `TODO` | `-` | `analysis/step0_audit.json` |
| `R001` | `Step 0.5` | 小样本摸底探针（人工签核） | `all candidate methods` | `pilot` | `P0` | `TODO` | `-` | `experiment/outputs/step0_5/probe_summary.md` |
| `R002` | `Exp 1` | `<RQ1>` | `<待按 S03 展开>` | `<eval>` | `P0` | `TODO` | `-` | `<analysis/exp1_*.json>` |

## 更新规则
1. 每次提交、完成、重试或止损一个实验（或一批队列波次），立即更新对应行状态与“当前进度摘要”；
2. 状态变为 `DONE` 或 `STUCK` 后，必须同步在 [`EXPERIMENT_LOG.md`](./EXPERIMENT_LOG.md) 追加完整记录；
3. 自动 Debug 触发干净重写时，**严禁删除或重置本文件**。
