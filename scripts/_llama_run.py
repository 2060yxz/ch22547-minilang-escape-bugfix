#!/usr/bin/env python3
"""_llama_run.py —— llama.cpp 本地推理驱动（llama-cpp-python）。

用法::

    python3 scripts/_llama_run.py --model MODEL.gguf --prompt-file p.md \
        --out raw.txt --ctx 16384 --n-ctx 32768 --max-tokens 4096 \
        --temperature 0.2 --threads 8

只负责把提示词送进模型、把原始输出写文件；判分与抽取在别的脚本里做。
"""

import argparse
import os
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--prompt-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ctx", type=int, default=16384)
    ap.add_argument("--n-ctx", type=int, default=32768)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--seed", type=int, default=20261223)
    args = ap.parse_args()

    try:
        from llama_cpp import Llama
    except ImportError:
        print("需要 llama-cpp-python：pip install llama-cpp-python", file=sys.stderr)
        return 2

    prompt = open(args.prompt_file, encoding="utf-8").read()

    llm = Llama(
        model_path=args.model,
        n_ctx=args.n_ctx,
        n_threads=args.threads,
        seed=args.seed,
        verbose=False,
    )

    # 用 chat 模板，保证 instruct 模型行为正常
    try:
        out = llm.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
            max_tokens=args.max_tokens,
            temperature=args.temperature,
        )
        text = out["choices"][0]["message"]["content"]
        usage = out.get("usage", {})
    except Exception:
        text = llm(prompt, max_tokens=args.max_tokens, temperature=args.temperature)
        usage = {}

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    sys.stderr.write("usage=%s chars=%d\n" % (usage, len(text)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
