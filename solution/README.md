# 参考解（solution/）

## 内容

| 文件 | 说明 |
|---|---|
| `escape_fixed.py` | 参考解：完整、可直接替换 `env/minilang/escape.py` 的修复版逃逸分析 |
| `escape_baseline.py` | 有缺陷的基线（与 `env/minilang/escape.py` 逐字节相同），供差分与判分脚本使用 |
| `patch.diff` | 从基线到参考解的统一 diff（`git apply` 可直接应用） |

## 三处缺陷与修法

### 缺陷 1（违反 R5：容器逃逸 ⇒ 内容逃逸）

**基线**：`_vars_of()` 对列表字面量返回空集合，`_contents()` 也不登记列表元素，
于是「列表里的对象」与列表之间没有持有关系。

**症状**：只经由列表可达的对象被误判为不逃逸 → 放进帧竞技场 → 帧退出后列表
仍在用，元素成为悬垂引用（`UseAfterFreeError`）。

**修法**：
1. `_vars_of()` 对 `ListLit` 返回其元素引用的变量名（让列表持有元素）；
2. `_contents()` 把列表字面量的每个元素登记为该列表分配点的内容；
3. R5 传播（容器逃逸 ⇒ 内容逃逸）随之覆盖列表。

### 缺陷 2（违反 R2：`global_store` 是保留型调用）

**基线**：`RETAINING_BUILTINS` 为空，`global_store` 被当成不保留实参的内建。

**症状**：存入全局表的对象留在帧里 → 帧退出后全局表引用悬垂。

**修法**：`RETAINING_BUILTINS = {"global_store"}`，并在调用实参规则里对该集合
优先按「实参逃逸」处理。

### 缺陷 3（违反 R4：本地调用实参按形参逃逸性传染）

**基线**：本地函数调用的实参一律 `mark()`（判为逃逸），不区分该形参在 callee
内部是否逃逸。

**症状**：大量本可留在帧里的对象被无谓提升到堆 → `heap_alloc_count` 上升 →
GC 压力上升。

**修法**：改为「仅当 `idx in esc_params[callee]`（即该形参在 callee 内逃逸）时
才传染」，并保留 `esc_params` 的不动点迭代以覆盖「本地函数 → 本地函数」的传递。

## 应用方式

```bash
cd env
cp ../solution/escape_fixed.py minilang/escape.py
python3 -m unittest discover -s tests -t . -v      # 期望 10 项全绿
```

或直接打补丁：

```bash
cd env
git apply ../solution/patch.diff
```

## 自检

```bash
python3 scripts/verify.py solution/escape_fixed.py    # 期望 20/20 且 Blocking 达成
python3 scripts/verify.py env/minilang/escape.py      # 期望 Blocking 未达成（基线仍有缺陷）
```
