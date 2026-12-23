# Rubric —— MiniLang 逃逸分析缺陷修复（编译器/解释器 · Bug Fixing）

> 四维度 × 每维度 3–5 条判据。每条判据 = 检查点 + 判定方法（命令 / 差异比对 / 阈值），
> 跑一条命令即得是/否。判分脚本：`scripts/verify.py`（对参考解）与
> `scripts/trial_judge.py`（对强模型试做产物）。

**满分 20 分**（四维度各 5 分）。每条判据 1 分，维度内不封顶、不倒扣。
硬性：Blocking Criteria 任一步未达成（B1–B5），**总分记 0**，不论其余判据。

判定环境：Python 3.10+，仅标准库，无第三方依赖。

---

## 维度一：代码质量（5 分）

| # | 检查点 | 判定方法（可复跑命令） | 判为是 |
|---|---|---|---|
| 1.1 | 三处缺陷各自被定位到**具体规则违反**，而非靠改测试绕过 | `python3 scripts/verify.py --explain` 输出中列出被违反的规则编号 | 输出含 R4 / R5 / R2 三条规则编号，且分别对应缺陷 3 / 缺陷 1 / 缺陷 2 |
| 1.2 | 修复只动 `minilang/escape.py`，未改解释器/解析器 | `git diff --stat -- env/minilang/` 仅一行 `escape.py` | 变更文件集合 == {`minilang/escape.py`} |
| 1.3 | 修复后无残留调试代码 | `grep -nE "print\(|breakpoint|TODO|FIXME|XXX" env/minilang/escape.py` | 无匹配行 |
| 1.4 | 修复保持「只增不改」风格：既有函数/常量结构保留，未整体重写 | `python3 scripts/verify.py --api-surface` 比对公开 API 清单 | `analyze_program` / `reset` / `ALLOC_DECISIONS` / `_site` 四项均在，且 `RETAINING_BUILTINS`、`PURE_BUILTINS` 两个集合仍存在 |
| 1.5 | 逃逸分析在**语义等价**改写下不退化（对 20 个随机程序，逃逸结论与参考解一致） | `python3 scripts/verify.py --differential --cases 20 --seed 7` | 输出 `MISMATCH 0` |

---

## 维度二：测试质量（5 分）

| # | 检查点 | 判定方法 | 判为是 |
|---|---|---|---|
| 2.1 | 三处缺陷各有**独立**的失败用例（不是同一个用例同时挂三处） | `python3 -m unittest discover -s env/tests -t env -v 2>&1 \| grep -c "^FAIL\|^ERROR"` | ≥ 3 个失败项，且分别落在 T1 / T2 / T3 三个测试类 |
| 2.2 | 用例断言的是**可观测行为**，不是内部实现细节 | `grep -n "assert" env/tests/test_escape.py` 中断言对象 | 断言只涉及 `stdout` / `heap_alloc_count` / `frame_alloc_count`，不出现 `ALLOC_DECISIONS` 等内部符号 |
| 2.3 | 用例覆盖三处缺陷的**双向**后果（悬垂 + GC 压力） | 统计 `env/tests/` 中 `UseAfterFreeError` 相关用例数与 `heap_alloc_count` 相关用例数 | 两者均 ≥ 1 |
| 2.4 | 测试未被放宽：断言数量与用例名与基线一致 | `python3 scripts/verify.py --tests-intact` | 用例数 == 10，且用例名集合与基线完全一致 |
| 2.5 | 修复后全量测试通过，且**没有**被 skip/xfail 掩盖 | `python3 -m unittest discover -s env/tests -t env -v 2>&1 \| tail -3` | 末行 `OK`，且输出中无 `skipped` / `expected failure` |

---

## 维度三：修改范围（5 分）

| # | 检查点 | 判定方法 | 判为是 |
|---|---|---|---|
| 3.1 | 改动**行数**克制（最小修复面） | `git diff --numstat -- env/minilang/escape.py` | 新增+删除 ≤ 40 行 |
| 3.2 | 未改语言语义（语法、AST、解释器行为） | `git diff --stat -- env/minilang/lexer.py env/minilang/parser.py env/minilang/ast.py env/minilang/interp.py env/minilang/registry.py env/minilang/__init__.py` | 无输出 |
| 3.3 | 未改测试文件 | `git diff --stat -- env/tests/` | 无输出 |
| 3.4 | 未通过「关掉检查/加特判/吞异常」绕过缺陷 | `python3 scripts/verify.py --no-cheat` | 输出 `CHEAT 0`（脚本会检测 try/except 吞异常、`if False`、`return` 提前返回、删除断言等手法） |
| 3.5 | 未新增对外依赖（无 pip 安装、无网络访问） | `grep -rnE "^import |^from " env/minilang/ \| grep -vE "minilang|typing|dataclasses|__future__"` | 无输出（仅标准库与本包内导入） |

---

## 维度四：代码规范（5 分）

| # | 检查点 | 判定方法 | 判为是 |
|---|---|---|---|
| 4.1 | 命名与既有风格一致（snake_case 函数、私有前缀 `_` 保持） | `python3 scripts/verify.py --style` | 退出码 0 |
| 4.2 | 每个新增/修改的分支都有解释**为什么**（注释指向规则编号） | `python3 scripts/verify.py --comments` | 新增注释中至少出现一次 `R2`/`R4`/`R5` 规则编号引用 |
| 4.3 | 类型标注完整（新函数签名带标注） | `python3 scripts/verify.py --style` | 退出码 0（无标注的公开函数数 == 0） |
| 4.4 | 无超长行（≤ 100 列） | `awk 'length>100 {c++} END{print c+0}' env/minilang/escape.py` | 输出 0 |
| 4.5 | 无死代码（未被引用的模块级常量/函数） | `python3 scripts/verify.py --deadcode` | 输出 `DEAD 0` |

---

## 附：判分脚本用法

```bash
# 对参考解做全量自检（客户侧复跑）
python3 scripts/verify.py                 # 逐条判据 PASS/FAIL + 总分
python3 scripts/verify.py --explain       # 附加：缺陷→规则违反的对应说明

# 对强模型试做产物复跑判分
python3 scripts/trial_judge.py trial/attempt/            # 判分并写 trial/score.json
python3 scripts/trial_judge.py trial/attempt/ --rerun    # 重跑被试模型记录的复跑命令

# 素材来源与许可证清单核对
python3 scripts/check_sources.py
```

## Blocking Criteria 对照

| 步骤 | 对应判据 |
|---|---|
| B1 复现三处缺陷 | 2.1 |
| B2 修好缺陷 1（列表元素随容器逃逸，R5） | 1.1、2.3、2.5 |
| B3 修好缺陷 2（`global_store` 实参逃逸，R2） | 1.1、2.3、2.5 |
| B4 修好缺陷 3（本地调用实参按形参逃逸性传染，R4） | 1.1、2.3、2.5 |
| B5 全量回归 + 越权检查 | 2.4、2.5、3.1–3.5、1.2、1.3 |
