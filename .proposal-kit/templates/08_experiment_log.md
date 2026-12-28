# Experiment Log（永久实验记录账本）

> **项目**：`<PROJECT_TITLE>`  
> **定位**：永久追加式实验事实记录——无论成功、阴性还是止损失败，每次实验结束后立即追加一条完整记录（含配置、核心结果、复现命令与踩坑备忘）。  
> **与 `EXPERIMENT_TRACKER.md` 分工**：[`EXPERIMENT_TRACKER.md`](./EXPERIMENT_TRACKER.md) 记录执行队列状态；本文件永久保存“实际跑了什么、产出多少、如何复现、学到了什么”。  
> **防自毒化红线**：仅记录可复现的实验事实、明确根因与有效修复方案；**不要将瞬时网络波动、临时限流或“某工具/模型做不了 X”的猜测写成永久结论**。

---

## [示例模板] Run `R000` — `<阶段与实验简称>`（`<YYYY-MM-DD>`）

- **阶段与对应 RQ**：`<Step 0 / Exp 1 | RQ1>`
- **代码版本 / 配置**：`git commit <sha>` ｜ `configs/<file>.yaml` ｜ `seeds: [...]`
- **硬件与耗时**：`<主机名 / GPU 型号与卡数 / 实际 GPU·h>`
- **产出文件与校验**：`<analysis/...json>`（`verify_cmd`: `PASS / FAIL`）

### 核心结果表

| 方法 / 变体 | 数据集 / Split | 主指标 | 辅助 / 对照指标 | 备注（如 3-seed mean ± std） |
| --- | --- | --- | --- | --- |
| `<Baseline>` | `<split>` | `<val>` | `<val>` | `<reproduced>` |
| `<Variant>` | `<split>` | `<val>` | `<val>` | `<notes>` |

### 结论与踩坑备忘
- **是否支持预设假说**：`<Yes / Partial / No / Calibration Only>`
- **一句话结论**：`<数据实际表明了什么>`
- **工程 / 调试备忘（如有）**：`<例如 OOM/超参发散根因及最终生效修复；无则写 None>`

### 精确复现命令
```bash
# 完整可复现启动命令（含随机种子与输出目录）
python experiment/scripts/<entry>.py --config experiment/configs/<cfg>.yaml --seed 42
```

---

<!-- 以下按时间顺序持续追加真实实验记录，严禁覆盖或删改历史条目 -->
