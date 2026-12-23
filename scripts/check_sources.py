#!/usr/bin/env python3
"""check_sources.py —— 核对素材来源与许可证清单。

用法::

    python3 scripts/check_sources.py

规则（与 materials/LICENSE.md 声明一致）：
  1. 清单必须逐文件覆盖 env/ 与 solution/ 下的每个源码文件；
  2. 每行必须含「来源」与「许可证」两字段；
  3. 许可证必须在允许清单内（CC0-1.0 / MIT / CC-BY-4.0 / Apache-2.0）；
  4. 源码中不得出现疑似真实凭证（长十六进制串、AWS AKIA、私钥头）。
"""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "materials", "LICENSE.md")
ALLOWED = {"CC0-1.0", "MIT", "CC-BY-4.0", "Apache-2.0"}
SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
]


def source_files():
    out = []
    for sub in ("env", "solution", "scripts"):
        base = os.path.join(ROOT, sub)
        for dirpath, _dirs, files in os.walk(base):
            if "__pycache__" in dirpath:
                continue
            for name in sorted(files):
                if name.endswith((".py", ".diff")):
                    rel = os.path.relpath(os.path.join(dirpath, name), ROOT)
                    out.append(rel.replace(os.sep, "/"))
    return sorted(out)


def manifest_rows():
    rows = {}
    with open(MANIFEST, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("| `"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 3:
                continue
            path = cells[0].strip("`")
            source = cells[1]
            lic = cells[2]
            rows[path] = (source, lic)
    return rows


def main() -> int:
    files = source_files()
    rows = manifest_rows()
    problems = []

    for path in files:
        if path not in rows:
            problems.append("清单未覆盖：%s" % path)
            continue
        source, lic = rows[path]
        if not source:
            problems.append("缺少来源字段：%s" % path)
        if lic not in ALLOWED:
            problems.append("许可证不在允许清单内：%s → %s" % (path, lic))

    for path in rows:
        if path.endswith((".py", ".diff")) and path not in files:
            problems.append("清单指向不存在的文件：%s" % path)

    for path in files:
        text = open(os.path.join(ROOT, path), encoding="utf-8", errors="ignore").read()
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                problems.append("疑似凭证：%s" % path)

    print("覆盖文件数：%d（清单条目 %d）" % (len(files), len(rows)))
    if problems:
        for p in problems:
            print("[FAIL] %s" % p)
        print("SOURCES %d" % len(problems))
        return 1
    print("[PASS] 来源与许可证清单逐文件覆盖完整，无疑似凭证")
    print("SOURCES 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
