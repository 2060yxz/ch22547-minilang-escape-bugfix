"""MiniLang 解释器（原创合成）。

内存模型：
  * ``heap`` 分配：对象进入全局堆，存活到程序结束；计入 ``heap_alloc_count``，
    用于观测 GC 压力。
  * ``frame`` 分配：对象进入当前栈帧的竞技场，函数返回时整帧释放；
    若此后仍被引用，访问时抛 ``UseAfterFreeError``（悬垂引用）。

分配策略由 escape.py 的逃逸分析决定。
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from . import escape as escape_mod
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


class MiniLangError(Exception):
    pass


class UseAfterFreeError(MiniLangError):
    """访问已被释放的栈帧对象（悬垂引用）。"""


@dataclass
class Obj:
    oid: int
    type_name: str
    fields: Dict[str, Any] = field(default_factory=dict)
    items: List[Any] = field(default_factory=list)
    freed: bool = False


@dataclass
class Frame:
    locals: Dict[str, Any] = field(default_factory=dict)
    arena: List[Obj] = field(default_factory=list)
    name: str = "<main>"


@dataclass
class RunResult:
    stdout: List[str] = field(default_factory=list)
    heap_alloc_count: int = 0
    frame_alloc_count: int = 0
    freed_count: int = 0


class Interp:
    def __init__(self, program: List[Stmt]):
        self.program = program
        self.stdout: List[str] = []
        self.heap: List[Obj] = []
        self.global_store: List[Any] = []
        self.heap_alloc_count = 0
        self.frame_alloc_count = 0
        self.freed_count = 0
        self._next_oid = 1
        escape_mod.reset()
        escape_mod.analyze_program()

    # ------------------------------------------------------------ 入口
    def run(self) -> RunResult:
        frame = Frame(name="<program>")
        try:
            for st in self.program:
                self.exec_stmt(st, frame)
            # 顶层定义的 main() 视为程序入口
            main_fn = registry.lookup("main")
            if main_fn is not None:
                self.invoke(main_fn, [])
        except ReturnSignal:
            pass
        return RunResult(
            stdout=self.stdout,
            heap_alloc_count=self.heap_alloc_count,
            frame_alloc_count=self.frame_alloc_count,
            freed_count=self.freed_count,
        )

    # ------------------------------------------------------------ 语句
    def exec_stmt(self, st: Stmt, frame: Frame) -> None:
        if isinstance(st, Let):
            frame.locals[st.name] = self.eval(st.value, frame)
        elif isinstance(st, Assign):
            frame.locals[st.name] = self.eval(st.value, frame)
        elif isinstance(st, FieldAssign):
            obj = self.eval(Name(st.obj), frame)
            self.check_alive(obj)
            if not isinstance(obj, Obj):
                raise MiniLangError(f"cannot set field on non-object {type(obj).__name__}")
            obj.fields[st.field] = self.eval(st.value, frame)
        elif isinstance(st, Return):
            raise ReturnSignal(self.eval(st.value, frame))
        elif isinstance(st, Print):
            self.stdout.append(self.format(self.eval(st.value, frame)))
        elif isinstance(st, If):
            if self.truthy(self.eval(st.cond, frame)):
                for s in st.body:
                    self.exec_stmt(s, frame)
        elif isinstance(st, While):
            while self.truthy(self.eval(st.cond, frame)):
                for s in st.body:
                    self.exec_stmt(s, frame)
        elif isinstance(st, FuncDef):
            frame.locals[st.name] = st
        elif isinstance(st, CallStmt):
            self.eval(st, frame)
        elif isinstance(st, ExprStmt):
            self.eval(st.value, frame)
        else:
            raise MiniLangError(f"unsupported statement {type(st).__name__}")

    # ------------------------------------------------------------ 表达式
    def eval(self, expr, frame: Frame):
        if isinstance(expr, Num):
            return expr.value
        if isinstance(expr, Name):
            if expr.id in frame.locals:
                return frame.locals[expr.id]
            if expr.id in registry.FUNCTIONS:
                return registry.FUNCTIONS[expr.id]
            raise MiniLangError(f"undefined name {expr.id!r}")
        if isinstance(expr, New):
            args = [self.eval(a, frame) for a in expr.args]
            obj = self.allocate(expr, frame, expr.type_name)
            obj.items = args
            return obj
        if isinstance(expr, ListLit):
            items = [self.eval(i, frame) for i in expr.items]
            lst = self.allocate(expr, frame, "List")
            lst.items = items
            return lst
        if isinstance(expr, Attr):
            obj = self.eval(expr.obj, frame)
            self.check_alive(obj)
            if not isinstance(obj, Obj):
                raise MiniLangError("attribute access on non-object")
            if expr.field not in obj.fields:
                raise MiniLangError(f"no field {expr.field!r} on {obj.type_name}")
            return obj.fields[expr.field]
        if isinstance(expr, Index):
            container = self.eval(expr.obj, frame)
            self.check_alive(container)
            idx = self.eval(expr.index, frame)
            if not isinstance(container, Obj) or not isinstance(idx, int):
                raise MiniLangError("index on non-list")
            if idx < 0 or idx >= len(container.items):
                raise MiniLangError("index out of range")
            item = container.items[idx]
            self.check_alive(item)
            return item
        if isinstance(expr, Bin):
            left = self.eval(expr.left, frame)
            right = self.eval(expr.right, frame)
            return self.binop(expr.op, left, right)
        if isinstance(expr, Call):
            return self.call(expr, frame)
        if isinstance(expr, CallStmt):
            return self.call(expr, frame)
        raise MiniLangError(f"unsupported expression {type(expr).__name__}")

    def call(self, expr, frame: Frame):
        name = expr.func.id if isinstance(expr.func, Name) else None
        args = [self.eval(a, frame) for a in expr.args]
        if name in ("print", "len", "type_of", "global_len", "global_get"):
            return self.builtin(name, args)
        if name == "global_store":
            self.global_store.append(args[0] if args else None)
            return None
        if name == "global_push":
            target = args[0] if args else None
            if not isinstance(target, Obj):
                raise MiniLangError("global_push expects a list")
            target.items.append(args[1] if len(args) > 1 else None)
            return None
        fn = registry.lookup(name)
        if fn is None:
            raise MiniLangError(f"unknown function {name!r}")
        return self.invoke(fn, args)

    def invoke(self, fn: FuncDef, args: List[Any]):
        callee_frame = Frame(name=fn.name)
        if len(args) != len(fn.params):
            raise MiniLangError(f"{fn.name}() expects {len(fn.params)} args")
        for pname, val in zip(fn.params, args):
            callee_frame.locals[pname] = val
        try:
            for st in fn.body:
                self.exec_stmt(st, callee_frame)
            result = None
        except ReturnSignal as r:
            result = r.value
        finally:
            self.release_frame(callee_frame)
        return result

    def release_frame(self, frame: Frame) -> None:
        for obj in frame.arena:
            obj.freed = True
            obj.fields.clear()
            obj.items.clear()
            self.freed_count += 1

    # ------------------------------------------------------------ 内存
    def allocate(self, node, frame: Frame, type_name: str) -> Obj:
        decision = escape_mod.ALLOC_DECISIONS.get(escape_mod._site(node), "heap")
        obj = Obj(oid=self._next_oid, type_name=type_name)
        self._next_oid += 1
        if decision == "heap":
            self.heap.append(obj)
            self.heap_alloc_count += 1
        else:
            frame.arena.append(obj)
            self.frame_alloc_count += 1
        return obj

    def check_alive(self, obj) -> None:
        if isinstance(obj, Obj) and obj.freed:
            raise UseAfterFreeError(
                f"object #{obj.oid} ({obj.type_name}) was freed with its frame but is still referenced"
            )

    # ------------------------------------------------------------ 辅助
    def truthy(self, v) -> bool:
        if isinstance(v, bool):
            return v
        if isinstance(v, int):
            return v != 0
        raise MiniLangError("condition must be an integer")

    def binop(self, op: str, a, b):
        if op == "==":
            return a == b
        if op == "!=":
            return a != b
        if not isinstance(a, int) or not isinstance(b, int):
            raise MiniLangError(f"operator {op!r} requires integers")
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
        raise MiniLangError(f"unsupported operator {op!r}")

    def builtin(self, name: str, args: List[Any]):
        if name == "print":
            self.stdout.append(self.format(args[0] if args else None))
            return None
        if name == "len":
            v = args[0]
            if isinstance(v, Obj):
                return len(v.items)
            raise MiniLangError("len expects a list")
        if name == "global_len":
            return len(self.global_store)
        if name == "global_get":
            idx = args[0] if args else 0
            if not isinstance(idx, int) or idx < 0 or idx >= len(self.global_store):
                raise MiniLangError("global_get index out of range")
            got = self.global_store[idx]
            self.check_alive(got)
            return got
        if name == "type_of":
            v = args[0]
            self.check_alive(v)
            if isinstance(v, Obj):
                return v.type_name
            return "Int"
        raise MiniLangError(f"unknown builtin {name!r}")

    def format(self, v) -> str:
        if isinstance(v, Obj):
            if v.freed:
                return f"<freed {v.type_name} #{v.oid}>"
            if v.type_name == "List":
                return "[" + ", ".join(self.format(i) for i in v.items) + "]"
            return f"<{v.type_name} #{v.oid}>"
        return str(v)


class ReturnSignal(Exception):
    def __init__(self, value):
        super().__init__("return")
        self.value = value
