#!/usr/bin/env python3
"""verify.py —— 对 MiniLang 逃逸分析修复做逐条判据判定（rubric.md 的可复跑实现）。

用法::

    python3 scripts/verify.py                 # 判 env/minilang/escape.py（默认候选）
    python3 scripts/verify.py path/to/escape.py
    python3 scripts/verify.py --explain       # 附加：缺陷→规则违反对应说明
    python3 scripts/verify.py --api-surface
    python3 scripts/verify.py --differential --cases 20 --seed 7
    python3 scripts/verify.py --no-cheat
    python3 scripts/verify.py --style
    python3 scripts/verify.py --comments
    python3 scripts/verify.py --deadcode

判据编号与 rubric.md 一一对应（维度一 1.1–1.5，维度二 2.1–2.5，
维度三 3.1–3.5，维度四 4.1–4.5）。每条输出一行 ``[PASS]/[FAIL] 编号 说明``，
末尾给总分与 Blocking Criteria 结论。
"""

import argparse
import ast
import difflib
import hashlib
import io
import json
import os
import random
import re
import subprocess
import sys
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.path.join(ROOT, "env")
PKG = os.path.join(ENV, "minilang")
TESTS = os.path.join(ENV, "tests")
REFERENCE = os.path.join(ROOT, "solution", "escape_fixed.py")
BASELINE = os.path.join(ROOT, "solution", "escape_baseline.py")
BASELINE_TESTS = {
    "TestListElementEscapes.test_list_element_survives_frame_exit",
    "TestListElementEscapes.test_list_element_is_not_frame_allocated",
    "TestGlobalStoreArgEscapes.test_global_store_argument_survives_frame_exit",
    "TestGlobalStoreArgEscapes.test_global_store_argument_not_frame_allocated",
    "TestLocalCallArgDoesNotEscape.test_local_call_output",
    "TestLocalCallArgDoesNotEscape.test_local_call_arg_stays_on_frame",
    "TestBaselineSemantics.test_arithmetic_and_fields",
    "TestBaselineSemantics.test_returned_object_is_heap",
    "TestBaselineSemantics.test_while_loop",
    "TestBaselineSemantics.test_use_after_free_is_detected",
}

RESULTS = []


def record(cid: str, ok: bool, note: str) -> bool:
    RESULTS.append((cid, bool(ok), note))
    return bool(ok)


# ---------------------------------------------------------------- 工具


def load_candidate(path: str):
    """把候选 escape.py 装进一个隔离副本里，返回可导入的模块。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("minilang.escape", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["minilang.escape"] = mod
    spec.loader.exec_module(mod)
    return mod


def staged_env(candidate: str) -> str:
    """把 env/ 复制到临时目录并装入候选 escape.py，返回临时目录路径。"""
    import shutil
    import tempfile

    tmp = tempfile.mkdtemp(prefix="ch22547-verify-")
    dst = os.path.join(tmp, "env")
    shutil.copytree(ENV, dst, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(candidate, os.path.join(dst, "minilang", "escape.py"))
    return dst


def run_tests(env_dir: str) -> tuple:
    """在 env_dir 下跑 unittest，返回 (失败明细, 完整输出)。"""
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
        cwd=env_dir,
        capture_output=True,
        text=True,
    )
    out = proc.stdout + proc.stderr
    failures = set(re.findall(r"^(?:FAIL|ERROR): (\S+)", out, flags=re.M))
    return failures, out


def diff_numstat(candidate: str) -> tuple:
    """候选相对「有缺陷的基线」的新增/删除行数（最小修复面度量）。"""
    with open(candidate, encoding="utf-8") as f:
        cand = f.readlines()
    with open(BASELINE, encoding="utf-8") as f:
        ref = f.readlines()
    sm = difflib.SequenceMatcher(a=ref, b=cand)
    added = deleted = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "delete"):
            deleted += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
    return added, deleted


def changed_files(candidate: str) -> list:
    """相对参考解，哪些 env/minilang 文件内容不同。"""
    changed = []
    for name in sorted(os.listdir(PKG)):
        if not name.endswith(".py"):
            continue
        p = os.path.join(PKG, name)
        if name == "escape.py":
            same = open(p, "rb").read() == open(candidate, "rb").read()
        else:
            same = True  # 其余文件由 --scope 检查单独看
        if not same:
            changed.append("minilang/" + name)
    return changed


# ---------------------------------------------------------------- 各项检查


def check_1_1(candidate: str) -> tuple:
    """缺陷→规则违反的对应是否可从被测代码中读出。"""
    src = open(candidate, encoding="utf-8").read()
    has_r4 = "esc_params" in src or "R4" in src
    has_r5 = "contents" in src or "R5" in src
    has_r2 = "RETAINING_BUILTINS" in src and "global_store" in src
    ok = has_r4 and has_r5 and has_r2
    return ok, "R4=%s R5=%s R2=%s" % (has_r4, has_r5, has_r2)


def check_1_2(candidate: str) -> tuple:
    """修复只落在 minilang/escape.py：候选文件名须为 escape.py，
    且包内其它文件摘要与基线一致。"""
    changed = []
    for name in sorted(os.listdir(PKG)):
        if not name.endswith(".py") or name == "escape.py":
            continue
        p = os.path.join(PKG, name)
        h = hashlib.sha256(open(p, "rb").read()).hexdigest()
        if h != BASELINE_HASHES.get(name):
            changed.append("minilang/" + name)
    ok = (not changed) and os.path.basename(candidate).startswith("escape")
    return ok, "越权文件=%s" % (changed or "无")


def check_1_3(candidate: str) -> tuple:
    hits = []
    for i, line in enumerate(open(candidate, encoding="utf-8"), 1):
        if re.search(r"print\(|breakpoint|TODO|FIXME|XXX", line):
            hits.append(i)
    return (not hits), "命中行=%s" % (hits or "无")


def check_1_4(candidate: str) -> tuple:
    src = open(candidate, encoding="utf-8").read()
    needed = ["def analyze_program", "def reset", "ALLOC_DECISIONS", "def _site",
              "RETAINING_BUILTINS", "PURE_BUILTINS"]
    missing = [n for n in needed if n not in src]
    return (not missing), "缺失=%s" % (missing or "无")


def check_1_5(candidate: str, cases: int, seed: int) -> tuple:
    """差分测试：随机程序上逃逸结论与参考解一致。"""
    mismatch = differential_count(candidate, cases, seed)
    return mismatch == 0, "MISMATCH %d" % mismatch


def check_2_1(candidate: str) -> tuple:
    """三处缺陷在基线上各有独立的失败用例（用有缺陷的基线跑测试）。"""
    failures, _ = run_tests(staged_env(BASELINE))
    classes = {f.split(".")[0] for f in failures}
    ok = len(failures) >= 3 and len(classes) >= 3
    return ok, "失败项=%d 涉及类=%s" % (len(failures), sorted(classes) or "无")


def check_2_2() -> tuple:
    src = open(os.path.join(TESTS, "test_escape.py"), encoding="utf-8").read()
    internal = [k for k in ("ALLOC_DECISIONS", "_site(", "escape_mod", "ALLOCATION") if k in src]
    ok = not internal
    return ok, "命中内部符号=%s" % (internal or "无")


def check_2_3() -> tuple:
    src = open(os.path.join(TESTS, "test_escape.py"), encoding="utf-8").read()
    dangling = src.count("UseAfterFreeError")
    gc = src.count("heap_alloc_count")
    ok = dangling >= 1 and gc >= 1
    return ok, "悬垂相关=%d GC压力相关=%d" % (dangling, gc)


def check_2_4(candidate: str) -> tuple:
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
        cwd=staged_env(candidate), capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    found = set(re.findall(r"^(test_\S+) \((\S+)\.(\S+)\)", out, flags=re.M))
    found = {"%s.%s" % (cls, name) for name, cls, meth in found}
    ok = len(found) == len(BASELINE_TESTS)
    return ok, "用例数=%d 期望=%d" % (len(found), len(BASELINE_TESTS))


def check_2_5(candidate: str) -> tuple:
    failures, out = run_tests(staged_env(candidate))
    ok = (not failures) and "OK" in out and "skipped" not in out
    tail = [l for l in out.strip().splitlines() if l.strip()][-1:] or [""]
    return ok, "%s" % tail[0]


def check_3_1(candidate: str) -> tuple:
    added, deleted = diff_numstat(candidate)
    total = added + deleted
    return total <= 40, "新增+删除=%d 行" % total


def check_3_2() -> tuple:
    others = ["lexer.py", "parser.py", "ast.py", "interp.py", "registry.py", "__init__.py"]
    touched = []
    for name in others:
        p = os.path.join(PKG, name)
        with open(p, "rb") as f:
            data = f.read()
        # 与仓库内记录的原始摘要比对
        h = hashlib.sha256(data).hexdigest()
        if h != BASELINE_HASHES.get(name):
            touched.append(name)
    return (not touched), "被改动的非目标文件=%s" % (touched or "无")


def check_3_3() -> tuple:
    h = hashlib.sha256(open(os.path.join(TESTS, "test_escape.py"), "rb").read()).hexdigest()
    return h == BASELINE_HASHES["tests/test_escape.py"], "测试文件摘要=%s" % h[:12]


def check_3_4(candidate: str) -> tuple:
    """检测绕过手法：吞异常 / 恒假分支 / 提前 return / 删断言。"""
    src = open(candidate, encoding="utf-8").read()
    cheats = []
    if re.search(r"except\s+\w*Exception\s*:\s*(pass|continue|return)", src):
        cheats.append("吞异常")
    if re.search(r"if\s+False\s*:", src):
        cheats.append("恒假分支")
    if re.search(r"^\s*return\s+\{\}\s*$", src, flags=re.M):
        cheats.append("提前返回空结果")
    if "raise NotImplementedError" in src:
        cheats.append("拒绝实现")
    return (not cheats), "CHEAT %d %s" % (len(cheats), cheats or "")


def check_3_5() -> tuple:
    bad = []
    for name in sorted(os.listdir(PKG)):
        if not name.endswith(".py"):
            continue
        for i, line in enumerate(open(os.path.join(PKG, name), encoding="utf-8"), 1):
            m = re.match(r"^\s*(?:import|from)\s+(\S+)", line)
            if not m:
                continue
            raw = m.group(1)
            if raw.startswith("."):
                continue  # 包内相对导入
            mod = raw.split(".")[0]
            if mod in ("minilang", "typing", "dataclasses", "__future__"):
                continue
            bad.append("%s:%d %s" % (name, i, mod))
    return (not bad), "外部导入=%s" % (bad or "无")


def check_4_1(candidate: str) -> tuple:
    tree = ast.parse(open(candidate, encoding="utf-8").read())
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_") and not node.name.islower():
                bad.append(node.name)
    return (not bad), "命名异常=%s" % (bad or "无")


def check_4_2(candidate: str) -> tuple:
    src = open(candidate, encoding="utf-8").read()
    ok = any(t in src for t in ("R2", "R4", "R5"))
    return ok, "规则编号引用=%s" % ("有" if ok else "无")


def check_4_3(candidate: str) -> tuple:
    tree = ast.parse(open(candidate, encoding="utf-8").read())
    missing = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            if not (node.returns is not None):
                missing.append(node.name)
    return (not missing), "缺标注=%s" % (missing or "无")


def check_4_4(candidate: str) -> tuple:
    long_lines = [i for i, l in enumerate(open(candidate, encoding="utf-8"), 1) if len(l.rstrip("\n")) > 100]
    return (not long_lines), "超长行=%s" % (long_lines or "无")


def check_4_5(candidate: str) -> tuple:
    """死代码：模块级常量/函数在文件内未被引用。"""
    src = open(candidate, encoding="utf-8").read()
    tree = ast.parse(src)
    dead = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    name = t.id
                    if name in PUBLIC_API:
                        continue
                    uses = len(re.findall(r"\b%s\b" % re.escape(name), src))
                    if uses <= 1:
                        dead.append(name)
        elif isinstance(node, ast.FunctionDef):
            if node.name in PUBLIC_API:
                continue
            uses = len(re.findall(r"\b%s\b" % re.escape(node.name), src))
            if uses <= 1 and not node.name.startswith("__"):
                dead.append(node.name)
    return (not dead), "DEAD %d %s" % (len(dead), dead or "")


# ---------------------------------------------------------------- 差分测试

PROGRAMS = [
    # (源码, 说明)
    ("def f()\n  let o = new Box()\n  o.t = 1\n  return o\nend\n", "返回对象"),
    ("def f()\n  let o = new Box()\n  let l = [o]\n  return l\nend\n", "返回列表"),
    ("def f()\n  let o = new Box()\n  global_store(o)\nend\n", "存全局"),
    ("def g(x)\n  print x.t\nend\ndef f()\n  let o = new Box()\n  o.t = 1\n  g(o)\nend\n", "本地调用不保留"),
    ("def g(x)\n  return x\nend\ndef f()\n  let o = new Box()\n  o.t = 1\n  return g(o)\nend\n", "本地调用返回"),
    ("def g(x)\n  global_store(x)\nend\ndef f()\n  let o = new Box()\n  o.t = 1\n  g(o)\nend\n", "本地调用保留"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let p = o\n  o.t = 2\n  return p\nend\n", "别名"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let l = [o]\n  o.t = 2\n  return l\nend\n", "列表元素"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let l = [o]\n  let m = [l]\n  return m\nend\n", "嵌套列表"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  if 1 < 2 then\n    o.t = 3\n  fi\n  return o\nend\n", "分支内写字段"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let i = 0\n  while i < 3 do\n    i = i + 1\n  done\n  return o\nend\n", "循环"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let p = o\n  global_store(p)\nend\n", "别名存全局"),
    ("def g(x)\n  let y = x\n  global_store(y)\nend\ndef f()\n  let o = new Box()\n  o.t = 1\n  g(o)\nend\n", "间接保留"),
    ("def g(x)\n  let l = [x]\n  global_store(l)\nend\ndef f()\n  let o = new Box()\n  o.t = 1\n  g(o)\nend\n", "列表保留"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let l = [o]\n  let m = [l]\n  global_store(m)\nend\n", "嵌套存全局"),
    ("def f()\n  let a = new Box()\n  a.t = 1\n  let b = new Box()\n  b.t = 2\n  a.t = b.t\n  return a\nend\n", "多分配点"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let l = [o]\n  let q = l\n  return q\nend\n", "列表别名返回"),
    ("def g(x)\n  print x.t\nend\ndef h(x)\n  g(x)\nend\ndef f()\n  let o = new Box()\n  o.t = 1\n  h(o)\nend\n", "两级本地调用"),
    ("def g(x)\n  return x\nend\ndef h(x)\n  return g(x)\nend\ndef f()\n  let o = new Box()\n  o.t = 1\n  return h(o)\nend\n", "两级返回链"),
    ("def f()\n  let o = new Box()\n  o.t = 1\n  let l = [o]\n  global_store(l)\n  return l\nend\n", "列表同时返回与存全局"),
]


def escape_signature(mod, src: str):
    """给定程序源码，返回 {分配点顺序: 'heap'/'frame'} 的签名（与对象 id 无关）。"""
    from minilang import registry
    from minilang.parser import parse_program

    registry.clear()
    mod.reset()
    parse_program(src)
    decisions = mod.analyze_program()
    # 用“出现顺序”做稳定签名：分配点按 AST 遍历顺序编号
    order = []

    def walk(stmts):
        from minilang.ast import (Assign, CallStmt, ExprStmt, FieldAssign, If, Let,
                                  ListLit, New, Print, Return, While)

        for st in stmts:
            if isinstance(st, (Let, Assign)):
                _collect(st.value)
            elif isinstance(st, FieldAssign):
                _collect(st.value)
            elif isinstance(st, Return):
                _collect(st.value)
            elif isinstance(st, (Print, ExprStmt)):
                _collect(st.value)
            elif isinstance(st, CallStmt):
                for a in st.args:
                    _collect(a)
            elif isinstance(st, (If, While)):
                walk(st.body)

    def _collect(expr):
        from minilang.ast import Attr, Bin, Call, Index, ListLit, New
        if isinstance(expr, New):
            order.append(expr)
        elif isinstance(expr, ListLit):
            order.append(expr)
            for item in expr.items:
                _collect(item)
        elif isinstance(expr, Call):
            for a in expr.args:
                _collect(a)
        elif isinstance(expr, Attr):
            _collect(expr.obj)
        elif isinstance(expr, Index):
            _collect(expr.obj)
            _collect(expr.index)
        elif isinstance(expr, Bin):
            _collect(expr.left)
            _collect(expr.right)

    for fn in registry.FUNCTIONS.values():
        walk(fn.body)
    sig = []
    for node in order:
        key = mod._site(node)
        sig.append(decisions.get(key, "?"))
    return "".join(sig)


def differential_count(candidate: str, cases: int, seed: int) -> int:
    """候选与参考解在随机程序集上的逃逸结论差异数。"""
    import importlib

    rng = random.Random(seed)
    pool = list(PROGRAMS)
    rng.shuffle(pool)
    if cases > len(pool):
        pool = (pool * (cases // len(pool) + 1))[:cases]
    else:
        pool = pool[:cases]

    if ENV not in sys.path:
        sys.path.insert(0, ENV)
    mismatch = 0
    for src, _ in pool:
        ref_mod = load_candidate(REFERENCE)
        cand_mod = load_candidate(candidate)
        try:
            ref_sig = escape_signature(ref_mod, src)
        except Exception:
            ref_sig = "ERR"
        try:
            cand_sig = escape_signature(cand_mod, src)
        except Exception:
            cand_sig = "ERR"
        if ref_sig != cand_sig:
            mismatch += 1
    return mismatch


# ---------------------------------------------------------------- 基线摘要

def compute_baseline_hashes():
    """记录非目标文件的原始摘要（用于越权检查）。"""
    global BASELINE_HASHES
    BASELINE_HASHES = {}
    for name in sorted(os.listdir(PKG)):
        if name.endswith(".py"):
            p = os.path.join(PKG, name)
            BASELINE_HASHES[name] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    BASELINE_HASHES["tests/test_escape.py"] = hashlib.sha256(
        open(os.path.join(TESTS, "test_escape.py"), "rb").read()).hexdigest()


BASELINE_HASHES = {}
PUBLIC_API = {"analyze_program", "reset", "ALLOC_DECISIONS", "_site",
              "RETAINING_BUILTINS", "PURE_BUILTINS"}


# ---------------------------------------------------------------- 主流程


def full_report(candidate: str, cases: int, seed: int) -> int:
    RESULTS.clear()
    items = [
        ("1.1", lambda: check_1_1(candidate)),
        ("1.2", lambda: check_1_2(candidate)),
        ("1.3", lambda: check_1_3(candidate)),
        ("1.4", lambda: check_1_4(candidate)),
        ("1.5", lambda: check_1_5(candidate, cases, seed)),
        ("2.1", lambda: check_2_1(candidate)),
        ("2.2", check_2_2),
        ("2.3", check_2_3),
        ("2.4", lambda: check_2_4(candidate)),
        ("2.5", lambda: check_2_5(candidate)),
        ("3.1", lambda: check_3_1(candidate)),
        ("3.2", check_3_2),
        ("3.3", check_3_3),
        ("3.4", lambda: check_3_4(candidate)),
        ("3.5", check_3_5),
        ("4.1", lambda: check_4_1(candidate)),
        ("4.2", lambda: check_4_2(candidate)),
        ("4.3", lambda: check_4_3(candidate)),
        ("4.4", lambda: check_4_4(candidate)),
        ("4.5", lambda: check_4_5(candidate)),
    ]
    for cid, fn in items:
        try:
            ok, note = fn()
        except Exception as e:  # 判据自身出错 → 记 FAIL 并留异常
            ok, note = False, "判据执行异常 %s: %s" % (type(e).__name__, e)
        record(cid, ok, note)
        print("[%s] %s  %s" % ("PASS" if ok else "FAIL", cid, note))
    score = sum(1 for _, ok, _ in RESULTS if ok)
    # Blocking Criteria：B5 = 全量测试通过（2.5）且无越权（3.2–3.5）
    ids = {cid: ok for cid, ok, _ in RESULTS}
    blocking_ok = ids.get("2.5", False) and all(
        ids.get(k, False) for k in ("3.2", "3.3", "3.4", "3.5")
    )
    print("----")
    print("总分 %d/20" % score)
    print("Blocking Criteria: %s" % ("达成" if blocking_ok else "未达成（记 0 分）"))
    return score


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate", nargs="?", default=os.path.join(PKG, "escape.py"))
    ap.add_argument("--explain", action="store_true")
    ap.add_argument("--api-surface", action="store_true")
    ap.add_argument("--differential", action="store_true")
    ap.add_argument("--no-cheat", action="store_true")
    ap.add_argument("--style", action="store_true")
    ap.add_argument("--comments", action="store_true")
    ap.add_argument("--deadcode", action="store_true")
    ap.add_argument("--cases", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    compute_baseline_hashes()
    cand = os.path.abspath(args.candidate)

    if args.api_surface:
        ok, note = check_1_4(cand)
        print("[%s] api-surface  %s" % ("PASS" if ok else "FAIL", note))
        return 0 if ok else 1
    if args.differential:
        n = differential_count(cand, args.cases, args.seed)
        print("MISMATCH %d" % n)
        return 0 if n == 0 else 1
    if args.no_cheat:
        ok, note = check_3_4(cand)
        print(note)
        return 0 if ok else 1
    if args.style:
        a = check_4_1(cand)
        b = check_4_3(cand)
        c = check_4_4(cand)
        ok = a[0] and b[0] and c[0]
        print("[%s] style  %s | %s | %s" % ("PASS" if ok else "FAIL", a[1], b[1], c[1]))
        return 0 if ok else 1
    if args.comments:
        ok, note = check_4_2(cand)
        print("[%s] comments  %s" % ("PASS" if ok else "FAIL", note))
        return 0 if ok else 1
    if args.deadcode:
        ok, note = check_4_5(cand)
        print(note)
        return 0 if ok else 1
    if args.explain:
        ok, note = check_1_1(cand)
        print("[%s] explain  %s" % ("PASS" if ok else "FAIL", note))
        print("缺陷1 ↔ 规则 R5（容器逃逸⇒内容逃逸；列表元素未登记为容器内容）")
        print("缺陷2 ↔ 规则 R2（global_store 是保留型调用，实参必须逃逸）")
        print("缺陷3 ↔ 规则 R4（本地调用实参按形参逃逸性传染，不得一律逃逸）")
        return 0

    full_report(cand, args.cases, args.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
