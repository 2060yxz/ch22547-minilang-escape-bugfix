#!/usr/bin/env python3
"""trial_judge.py —— 对强模型试做产物做逐条判据判定，落盘 score.json。

用法::

    python3 scripts/trial_judge.py trial/attempt
    python3 scripts/trial_judge.py trial/attempt --rerun

输入目录需含：
  raw_output.txt      模型原始输出（逐字保留）
  prompt.md           给模型的完整提示词
  meta.json           模型/参数/耗时等元信息
  escape_candidate.py 模型给出的修复后文件（由 run_model_trial.py 抽取）

输出：
  trial/<dir>/score.json    逐条判据 PASS/FAIL + 总分 + Blocking 结论
  trial/<dir>/judge.txt     人读版判分明细
"""

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFY = os.path.join(ROOT, "scripts", "verify.py")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--rerun", action="store_true", help="额外复跑被试模型的复跑命令")
    args = ap.parse_args()

    d = os.path.abspath(args.dir)
    cand = os.path.join(d, "escape_candidate.py")
    meta_path = os.path.join(d, "meta.json")

    if not os.path.exists(cand):
        print("缺少候选文件：%s" % cand, file=sys.stderr)
        return 2

    meta = {}
    if os.path.exists(meta_path):
        meta = json.load(open(meta_path, encoding="utf-8"))

    # 用 verify.py 逐条判据判分
    proc = subprocess.run(
        [sys.executable, VERIFY, cand],
        capture_output=True, text=True, cwd=ROOT,
    )
    lines = [l for l in (proc.stdout + proc.stderr).splitlines() if l.strip()]
    items = []
    score = 0
    total = 20
    blocking = None
    for line in lines:
        if line.startswith("[PASS]") or line.startswith("[FAIL]"):
            cid = line.split()[1]
            ok = line.startswith("[PASS]")
            items.append({"id": cid, "pass": ok, "detail": line})
            score += 1 if ok else 0
        elif line.startswith("总分"):
            m = line.split()
            score = int(m[1].split("/")[0])
            total = int(m[1].split("/")[1])
        elif line.startswith("Blocking Criteria"):
            blocking = line.split(":", 1)[1].strip()

    rerun = None
    if args.rerun:
        r = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
            cwd=os.path.join(ROOT, "env"),
            capture_output=True, text=True,
        )
        rerun = {
            "command": "python3 -m unittest discover -s tests -t . -v",
            "cwd": "env/",
            "returncode": r.returncode,
            "tail": (r.stdout + r.stderr).strip().splitlines()[-3:],
        }

    out = {
        "model": meta.get("model"),
        "backend": meta.get("backend"),
        "elapsed_sec": meta.get("elapsed_sec"),
        "criteria": items,
        "score": score,
        "total": total,
        "blocking_criteria": blocking,
        "rerun": rerun,
    }
    with open(os.path.join(d, "score.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    with open(os.path.join(d, "judge.txt"), "w", encoding="utf-8") as f:
        f.write("模型：%s（%s）\n" % (meta.get("model"), meta.get("backend")))
        f.write("耗时：%s 秒\n\n" % meta.get("elapsed_sec"))
        for it in items:
            f.write(it["detail"] + "\n")
        f.write("\n总分 %d/%d\nBlocking Criteria: %s\n" % (score, total, blocking))
        if rerun:
            f.write("\n复跑：%s（cwd=%s）→ rc=%d\n" % (
                rerun["command"], rerun["cwd"], rerun["returncode"]))
            f.write("\n".join(rerun["tail"]) + "\n")

    print("总分 %d/%d  Blocking: %s" % (score, total, blocking))
    return 0


if __name__ == "__main__":
    sys.exit(main())
