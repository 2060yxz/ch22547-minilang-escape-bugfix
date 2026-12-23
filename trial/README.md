# trial/ —— 强模型试做全记录

> 本目录记录一次**主流强模型**（Qwen3-Coder-30B-A3B-Instruct，GGUF Q4_K_M，
> 经 llama.cpp 本地推理）对本题的完整试做：提示词、原始输出、抽取出的候选修复、
> 元信息（模型/参数/耗时）、逐条判据判分、复跑记录。**不删不利记录**。

## 目录

| 文件 | 说明 |
|---|---|
| `attempt/prompt.md` | 给模型的完整提示词（题面 + 待修文件全文 + 硬性约束） |
| `attempt/raw_output.txt` | 模型原始输出，逐字保留（未清洗、未截断） |
| `attempt/escape_candidate.py` | 从原始输出中抽取出的修复后 `escape.py` |
| `attempt/meta.json` | 模型、推理后端、参数、耗时、返回码、字符数 |
| `attempt/score.json` | 逐条判据 PASS/FAIL、总分、Blocking 结论 |
| `attempt/judge.txt` | 人读版判分明细 + 复跑输出 |
| `attempt/复跑命令.md` | 被试模型的复跑命令与实际输出 |
| `判分说明.md` | 本次试做得分的解读（哪些判据失分、为什么） |

## 复跑方式

```bash
# 1) 复跑判分（不需要重跑模型）
python3 scripts/trial_judge.py trial/attempt --rerun

# 2) 完整重跑一次模型试做（需要本地 GGUF 与 llama-cpp-python）
python3 scripts/run_model_trial.py --model <MODEL>.gguf --out trial/attempt2 --judge
```

## 判分口径

判据与 rubric.md 完全一致，由 `scripts/verify.py` 实现，20 条各 1 分，满分 20。
**Blocking Criteria 任一步未达成 ⇒ 总分记 0**（无论其余判据）。
