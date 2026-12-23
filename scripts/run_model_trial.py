#!/usr/bin/env python3
"""run_model_trial.py —— 驱动一次强模型试做，并把全量记录落盘。

用法::

    python3 scripts/run_model_trial.py --model ~/work/qwen3coder30b.gguf \
        --out trial/attempt

流程：
  1. 把题面（task.md）+ 待修文件（env/minilang/escape.py）作为上下文喂给模型；
  2. 要求模型输出**完整的修复后 escape.py**（围栏代码块）；
  3. 原始输出、提示词、耗时、模型名、抽取出的候选文件全部落盘；
  4. 调用 trial_judge.py 判分。

模型通过 llama.cpp（llama-cpp-python）本地推理，无网络依赖。
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROMPT_TEMPLATE = """你是一位编译器方向的资深工程师。下面是一道 Bug Fixing 题的完整上下文。

## 题目（task.md）
{task}

## 待修文件 env/minilang/escape.py（有缺陷的基线）
```python
{baseline}
```

## 你的任务

修好上面文件里的三处逃逸分析缺陷，使其符合 task.md 的逃逸规则 R1–R6。
硬性约束：
1. 只允许修改 escape.py 本身，不得改动解释器/解析器/测试；
2. 不得删改测试、不得跳过用例、不得用 try/except 吞掉异常；
3. 保留既有公开 API：analyze_program()、reset()、ALLOC_DECISIONS、_site()；
4. 修复面尽量小（新增+删除 ≤ 40 行）；
5. 新增/修改的分支要写注释说明违反的是哪条规则（R2 / R4 / R5）。

请**只**输出修复后的完整 escape.py 文件内容，用一个 ```python 代码块包裹，
不要输出任何其它文字。
"""


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, flags=re.S)
    if not blocks:
        return ""
    # 取最长的一块
    return max(blocks, key=len).strip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="GGUF 路径")
    ap.add_argument("--out", default=os.path.join(ROOT, "trial", "attempt"))
    ap.add_argument("--ctx", type=int, default=16384)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--n-ctx", type=int, default=32768)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--judge", action="store_true", help="跑完后调用 trial_judge.py 判分")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    task = open(os.path.join(ROOT, "task.md"), encoding="utf-8").read()
    baseline = open(os.path.join(ROOT, "env", "minilang", "escape.py"), encoding="utf-8").read()
    prompt = PROMPT_TEMPLATE.format(task=task, baseline=baseline)

    with open(os.path.join(args.out, "prompt.md"), "w", encoding="utf-8") as f:
        f.write(prompt)

    driver = os.path.join(ROOT, "scripts", "_llama_run.py")
    cmd = [
        sys.executable, driver,
        "--model", args.model,
        "--prompt-file", os.path.join(args.out, "prompt.md"),
        "--out", os.path.join(args.out, "raw_output.txt"),
        "--ctx", str(args.ctx),
        "--n-ctx", str(args.n_ctx),
        "--max-tokens", str(args.max_tokens),
        "--temperature", str(args.temperature),
        "--threads", str(args.threads),
    ]
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    elapsed = time.time() - t0

    raw_path = os.path.join(args.out, "raw_output.txt")
    raw = open(raw_path, encoding="utf-8").read() if os.path.exists(raw_path) else ""
    candidate = extract_code(raw)
    if candidate:
        with open(os.path.join(args.out, "escape_candidate.py"), "w", encoding="utf-8") as f:
            f.write(candidate)

    meta = {
        "model": os.path.basename(args.model),
        "model_path": os.path.abspath(args.model),
        "backend": "llama.cpp (llama-cpp-python)",
        "ctx": args.ctx,
        "n_ctx": args.n_ctx,
        "max_tokens": args.max_tokens,
        "temperature": args.temperature,
        "threads": args.threads,
        "elapsed_sec": round(elapsed, 1),
        "returncode": proc.returncode,
        "stderr": proc.stderr[-2000:],
        "prompt_chars": len(prompt),
        "output_chars": len(raw),
        "candidate_extracted": bool(candidate),
    }
    with open(os.path.join(args.out, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(json.dumps(meta, ensure_ascii=False, indent=2))

    if args.judge:
        judge = os.path.join(ROOT, "scripts", "trial_judge.py")
        return subprocess.call([sys.executable, judge, args.out])
    return 0


if __name__ == "__main__":
    sys.exit(main())
