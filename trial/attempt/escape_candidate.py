"""逃逸分析（基线版本，含三处待修复缺陷）。

判定每个分配点（``new`` / 列表字面量）是否逃逸出创建它的栈帧。

契约见 task.md「逃逸规则」R1–R6：

R1  被函数返回的值逃逸：返回值直接持有的分配点、以及它间接持有的（经容器）；
R2  交给保留型内建（``global_store``）的实参逃逸；
R3  交给未知/外部函数的实参逃逸（保守）；
R4  交给本地函数 ``g`` 第 i 个实参：当且仅当 ``g`` 的第 i 个形参在 ``g``
    内部逃逸时，该实参才逃逸；
R5  容器逃逸 ⇒ 内容逃逸（列表字面量的元素、被写入对象的字段值）；
R6  变量逃逸 ⇒ 它持有的分配点逃逸；持有逃逸对象的变量本身也逃逸。

判定结果落到每个分配点：
    逃逸 ⇒ ``heap``（进入全局堆，计入 heap_alloc_count，GC 压力来源）；
    不逃逸 ⇒ ``frame``（放进当前栈帧的竞技场，随帧退出一起释放）。
"""

from typing import Dict, List, Set, Tuple

from . import registry
from .ast import (
    Assign,
    Attr,
    Bin,
    Call,
    CallStmt,
    ExprStmt,
    FieldAssign,
    FuncDef,
    If,
    Index,
    Let,
    ListLit,
    Name,
    New,
    Num,
    Print,
    Return,
    Stmt,
    While,
)

# 保留型内建：实参被存进全局表 ⇒ 逃逸。
RETAINING_BUILTINS = {"global_store"}
# 不保留的内建：实参不逃逸。
PURE_BUILTINS = {"print", "len", "type_of", "global_len", "global_get"}

ALLOC_DECISIONS: Dict[str, str] = {}


def reset() -> None:
    ALLOC_DECISIONS.clear()


def _site(node) -> str:
    """分配点标识（每个 ``new`` / 列表字面量各一个）。"""
    return f"s{id(node)}"


def _is_local(name: str) -> bool:
    return registry.lookup(name) is not None


def _direct_sites(expr) -> Set[str]:
    """表达式直接产生的分配点。"""
    if isinstance(expr, (New, ListLit)):
        return {_site(expr)}
    return set()


def _vars_of(expr) -> Set[str]:
    """表达式引用到的变量名。"""
    if isinstance(expr, Name):
        return {expr.id}
    if isinstance(expr, ListLit):
        return set()
    if isinstance(expr, New):
        out: Set[str] = set()
        for a in expr.args:
            out |= _vars_of(a)
        return out
    if isinstance(expr, Call):
        out: Set[str] = set()
        for a in expr.args:
            out |= _vars_of(a)
        return out
    if isinstance(expr, Attr):
        return _vars_of(expr.obj)
    if isinstance(expr, Index):
        return _vars_of(expr.obj) | _vars_of(expr.index)
    if isinstance(expr, Bin):
        return _vars_of(expr.left) | _vars_of(expr.right)
    return set()


class _Facts:
    """一个函数的静态事实。"""

    def __init__(self, fn: FuncDef):
        self.fn = fn
        self.params: List[str] = list(fn.params)
        self.assigns: List[Tuple[str, object]] = []
        self.fields: List[Tuple[str, object]] = []
        self.calls: List[Tuple[str, List[object]]] = []
        self.returns: List[object] = []


def _collect(fn: FuncDef) -> _Facts:
    facts = _Facts(fn)

    def walk_expr(expr):
        if isinstance(expr, (New, ListLit)):
            for a in getattr(expr, "args", []) or []:
                walk_expr(a)
            for item in getattr(expr, "items", []) or []:
                walk_expr(item)
        elif isinstance(expr, Call):
            callee = expr.func.id if isinstance(expr.func, Name) else "<external>"
            facts.calls.append((callee, list(expr.args)))
            for a in expr.args:
                walk_expr(a)
        elif isinstance(expr, Attr):
            walk_expr(expr.obj)
        elif isinstance(expr, Index):
            walk_expr(expr.obj)
            walk_expr(expr.index)
        elif isinstance(expr, Bin):
            walk_expr(expr.left)
            walk_expr(expr.right)

    def walk(stmts: List[Stmt]):
        for st in stmts:
            if isinstance(st, (Let, Assign)):
                facts.assigns.append((st.name, st.value))
                walk_expr(st.value)
            elif isinstance(st, FieldAssign):
                facts.fields.append((st.obj, st.value))
                walk_expr(st.value)
            elif isinstance(st, Return):
                facts.returns.append(st.value)
                walk_expr(st.value)
            elif isinstance(st, (If, While)):
                walk(st.body)
            elif isinstance(st, CallStmt):
                callee = st.func.id if isinstance(st.func, Name) else "<external>"
                facts.calls.append((callee, list(st.args)))
                for a in st.args:
                    walk_expr(a)
            elif isinstance(st, (Print, ExprStmt)):
                walk_expr(st.value)

    walk(fn.body)
    return facts


def _may_hold(facts: _Facts) -> Dict[str, Set[str]]:
    """变量 → 它可能持有的分配点（含别名传播）。"""
    lm: Dict[str, Set[str]] = {}

    def sites_of(expr) -> Set[str]:
        if isinstance(expr, Name):
            return set(lm.get(expr.id, set()))
        if isinstance(expr, (New, ListLit)):
            return {_site(expr)}
        return set()

    for var, expr in facts.assigns:
        got = _direct_sites(expr)
        if not isinstance(expr, ListLit):
            for v in _vars_of(expr):
                got |= lm.get(v, set())
        lm[var] = lm.get(var, set()) | got
    return lm


def _contents(facts: _Facts, lm: Dict[str, Set[str]]) -> Dict[str, Set[str]]:
    """容器分配点 → 它内部持有的分配点。"""
    contents: Dict[str, Set[str]] = {}

    def add(container: str, expr) -> None:
        got = _direct_sites(expr)
        for v in _vars_of(expr):
            got |= lm.get(v, set())
        contents[container] = contents.get(container, set()) | got

    def walk_expr(expr):
        if isinstance(expr, ListLit):
            for item in expr.items:
                walk_expr(item)
        elif isinstance(expr, New):
            for a in expr.args:
                walk_expr(a)
        elif isinstance(expr, Call):
            for a in expr.args:
                walk_expr(a)
        elif isinstance(expr, Attr):
            walk_expr(expr.obj)
        elif isinstance(expr, Index):
            walk_expr(expr.obj)
            walk_expr(expr.index)
        elif isinstance(expr, Bin):
            walk_expr(expr.left)
            walk_expr(expr.right)

    for var, expr in facts.assigns:
        # R5：列表字面量 [item] 的元素与列表容器建立持有边
        if isinstance(expr, ListLit):
            for item in expr.items:
                add(_site(expr), item)
        walk_expr(expr)
    for objvar, expr in facts.fields:
        for target in lm.get(objvar, set()):
            add(target, expr)
        walk_expr(expr)
    return contents


def analyze_program() -> Dict[str, str]:
    """分析整个程序，返回 {分配点 key: 'heap'|'frame'}。"""
    reset()
    facts: Dict[str, _Facts] = {name: _collect(fn) for name, fn in registry.FUNCTIONS.items()}
    may_hold: Dict[str, Dict[str, Set[str]]] = {n: _may_hold(f) for n, f in facts.items()}
    contents: Dict[str, Dict[str, Set[str]]] = {
        n: _contents(f, may_hold[n]) for n, f in facts.items()
    }

    # esc_vars[f]：逃逸变量名；esc_sites[f]：逃逸分配点；
    # esc_params[f]：逃逸形参下标
    esc_vars: Dict[str, Set[str]] = {n: set() for n in facts}
    esc_sites: Dict[str, Set[str]] = {n: set() for n in facts}
    esc_params: Dict[str, Set[int]] = {n: set() for n in facts}

    def value_sites(f: _Facts, expr) -> Set[str]:
        """表达式作为「一个值」所持有的分配点（含别名）。"""
        out = _direct_sites(expr)
        for v in _vars_of(expr):
            out |= may_hold[f.fn.name].get(v, set())
        return out

    for _round in range(60):
        changed = False

        for name, f in facts.items():
            lm = may_hold[name]
            cont = contents[name]
            ve = esc_vars[name]
            es = esc_sites[name]

            def mark(expr) -> bool:
                """把表达式持有的分配点判为逃逸。"""
                hit = False
                for s in value_sites(f, expr):
                    if s not in es:
                        es.add(s)
                        hit = True
                for v in _vars_of(expr):
                    if v not in ve:
                        ve.add(v)
                        hit = True
                return hit

            for _inner in range(40):
                inner = False

                # R1：返回值
                for expr in f.returns:
                    if mark(expr):
                        inner = True

                # 赋值：变量逃逸 ⇒ 它持有的分配点逃逸
                for var, expr in f.assigns:
                    if var in ve:
                        if mark(expr):
                            inner = True

                # R2 / R3 / R4：调用实参
                for callee, args in f.calls:
                    if callee in RETAINING_BUILTINS:
                        for arg in args:
                            if mark(arg):
                                inner = True
                    elif callee not in PURE_BUILTINS and not _is_local(callee):
                        for arg in args:
                            if mark(arg):
                                inner = True
                    elif _is_local(callee):
                        callee_params = facts[callee].params
                        for idx, arg in enumerate(args):
                            if idx >= len(callee_params):
                                break
                            # R4：仅当 g 的第 i 个形参在 g 内逃逸，第 i 个实参才传染
                            if idx in esc_params[callee]:
                                if mark(arg):
                                    inner = True

                # R5：容器逃逸 ⇒ 内容逃逸
                for s in list(es):
                    for t in cont.get(s, set()):
                        if t not in es:
                            es.add(t)
                            inner = True

                # 字段写入：对象逃逸 ⇒ 字段值逃逸
                for objvar, expr in f.fields:
                    obj_escapes = objvar in ve or bool(lm.get(objvar, set()) & es)
                    if obj_escapes:
                        if mark(expr):
                            inner = True

                if not inner:
                    break

            # R6：持有逃逸对象的变量本身也逃逸
            for var in list(lm.get(name, {})):
                if lm[name][var] & es and var not in ve:
                    ve.add(var)
                    changed = True

            # 形参逃逸：形参变量逃逸，或它持有的分配点逃逸
            for idx, pname in enumerate(f.params):
                if pname in ve or (lm.get(pname, set()) & es):
                    if idx not in esc_params[name]:
                        esc_params[name] = esc_params[name] | {idx}
                        changed = True

            if ve != esc_vars[name] or es != esc_sites[name]:
                changed = True
                esc_vars[name] = set(ve)
                esc_sites[name] = set(es)

        if not changed:
            break

    all_escaping: Set[str] = set()
    for s in esc_sites.values():
        all_escaping |= s

    for fn in registry.FUNCTIONS.values():
        for node in _fn_sites(fn):
            key = _site(node)
            ALLOC_DECISIONS[key] = "heap" if key in all_escaping else "frame"
    return ALLOC_DECISIONS


def _fn_sites(fn: FuncDef) -> List:
    out: List = []

    def collect(expr):
        if isinstance(expr, New):
            out.append(expr)
            for a in expr.args:
                collect(a)
        elif isinstance(expr, ListLit):
            out.append(expr)
            for item in expr.items:
                collect(item)
        elif isinstance(expr, Call):
            for a in expr.args:
                collect(a)
        elif isinstance(expr, Attr):
            collect(expr.obj)
        elif isinstance(expr, Index):
            collect(expr.obj)
            collect(expr.index)
        elif isinstance(expr, Bin):
            collect(expr.left)
            collect(expr.right)

    def walk(stmts):
        for st in stmts:
            if isinstance(st, (Let, Assign)):
                collect(st.value)
            elif isinstance(st, FieldAssign):
                collect(st.value)
            elif isinstance(st, Return):
                collect(st.value)
            elif isinstance(st, (Print, ExprStmt)):
                collect(st.value)
            elif isinstance(st, CallStmt):
                for a in st.args:
                    collect(a)
            elif isinstance(st, (If, While)):
                walk(st.body)

    walk(fn.body)
    return out
