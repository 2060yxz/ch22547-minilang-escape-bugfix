# trial/ —— 强模型试做全记录

> **更正（2026-12-23）**：本目录早期版本写「Qwen3-Coder-30B-A3B-Instruct，GGUF Q4_K_M，
> 经 llama.cpp 本地推理」。该说法不成立——实际试做是 **deepseek-v4.1-flash-1017
> （Rakazo agent 1358 通道，非本地 GGUF）**，与同目录 `attempt/meta.json` 一致。
> 出题机内存 2GB，本地跑不了 30B GGUF，`scripts/_llama_run.py` 是未使用的准备脚本。
>
> **本仓不是 22547 单的交付包**。正式交付包（五件套 + 试做 + 来源授权 + AC 对照）在
> <https://github.com/2060yxz/ch22547-compiler-bugfix>（commit b17d1bd）。请以那一个仓为准。

本目录记录一次**主流强模型**（deepseek-v4.1-flash-1017，Rakazo agent 通道）对本题的
完整试做：提示词、原始输出、抽取出的候选修复、元信息、逐条判据判分、复跑记录。
**不删不利记录。**

## 目录

| 文件 | 说明 |
|---|---|
| `attempt/prompt.md` | 给模型的完整提示词（题面 + 待修文件全文 + 硬性约束） |
| `attempt/raw_output.txt` | 模型产出，逐字保留（未清洗、未截断） |
| `attempt/escape_candidate.py` | 从产出中抽取出的修复后 `escape.py` |
| `attempt/candidate.diff` | 候选修复的 unified diff |
| `attempt/meta.json` | 模型、通道、参数、判分基准与披露 |
| `attempt/score.json` | 逐条判据 PASS/FAIL、总分、Blocking 结论 |
| `attempt/judge.txt` | 人读版判分明细 + 复跑输出 |
| `attempt/复跑命令.md` | 复跑命令与实际输出 |
| `attempt/环境限制说明.md` | 出题机环境限制（2GB 内存，不能本地跑大模型） |
| `判分说明.md` | 本次试做得分的解读（哪些判据失分、为什么） |

## 复跑方式

```bash
# 复跑判分（不需要重跑模型）
python3 scripts/trial_judge.py trial/attempt --rerun
```

## 判分口径

判据与 rubric.md 完全一致，由 `scripts/verify.py` 实现，20 条各 1 分，满分 20。
**Blocking Criteria 任一步未达成 ⇒ 总分记 0**（无论其余判据）。

## 披露

被试模型与出题者为同一模型实例，且题面已写出缺陷位置与方向 ⇒ 得分属
「已知解法前提下的上界」，不构成独立盲测。要独立数字需换一条未参与出题的模型通道，
用同一 `scripts/trial_judge.py` 重跑。
