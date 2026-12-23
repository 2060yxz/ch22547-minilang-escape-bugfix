"""MiniLang 的抽象语法树节点定义（原创合成）。"""

from dataclasses import dataclass, field
from typing import List, Optional


# ---------------------------------------------------------------- 语句


@dataclass
class Stmt:
    pass


@dataclass
class Let(Stmt):
    name: str
    value: "Expr"


@dataclass
class Assign(Stmt):
    name: str
    value: "Expr"


@dataclass
class FieldAssign(Stmt):
    obj: str
    field: str
    value: "Expr"


@dataclass
class Return(Stmt):
    value: "Expr"


@dataclass
class Print(Stmt):
    value: "Expr"


@dataclass
class If(Stmt):
    cond: "Expr"
    body: List[Stmt] = field(default_factory=list)


@dataclass
class While(Stmt):
    cond: "Expr"
    body: List[Stmt] = field(default_factory=list)


@dataclass
class FuncDef(Stmt):
    name: str
    params: List[str]
    body: List[Stmt]
    parent: Optional["FuncDef"] = None
    fid: int = -1


@dataclass
class ExprStmt(Stmt):
    value: "Expr"


# ---------------------------------------------------------------- 表达式


@dataclass
class Expr:
    pass


@dataclass
class Num(Expr):
    value: int


@dataclass
class Name(Expr):
    id: str


@dataclass
class New(Expr):
    type_name: str
    args: List[Expr] = field(default_factory=list)


@dataclass
class Call(Expr):
    func: Expr
    args: List[Expr] = field(default_factory=list)


@dataclass
class Attr(Expr):
    obj: Expr
    field: str


@dataclass
class Index(Expr):
    obj: Expr
    index: Expr


@dataclass
class ListLit(Expr):
    items: List[Expr] = field(default_factory=list)


@dataclass
class Bin(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class CallStmt(Expr):
    """``f(a, b)`` 作为语句出现（丢弃返回值）。"""

    func: Expr
    args: List[Expr] = field(default_factory=list)
