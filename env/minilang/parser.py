"""MiniLang 递归下降解析器（原创合成）。

文法（每行一条语句，块由关键字终止）::

    program := stmt*
    stmt    := 'def' IDENT '(' [params] ')' NEWLINE block 'end'
             | 'let' IDENT '=' expr
             | IDENT '.' IDENT '=' expr
             | IDENT '=' expr
             | 'return' expr
             | 'if' expr 'then' NEWLINE block 'fi'
             | 'while' expr 'do' NEWLINE block 'done'
             | 'print' expr
             | expr
    block   := stmt*
    expr    := 'new' IDENT '(' [expr (',' expr)*] ')'
             | '[' [expr (',' expr)*] ']'
             | IDENT '(' [expr (',' expr)*] ')'
             | expr '.' IDENT
             | expr '[' expr ']'
             | expr '+' expr | expr '-' expr | expr '*' expr
             | IDENT | NUMBER | '(' expr ')'
"""

from typing import List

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
from .lexer import Token, tokenize


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, tokens: List[Token]):
        self.toks = tokens
        self.i = 0

    # ------------------------------------------------------------ 基础工具
    def peek(self, k: int = 0) -> Token:
        j = self.i + k
        return self.toks[j] if j < len(self.toks) else self.toks[-1]

    def next(self) -> Token:
        t = self.toks[self.i]
        self.i += 1
        return t

    def at_kw(self, kw: str) -> bool:
        t = self.peek()
        return t.kind == "kw" and t.value == kw

    def at_op(self, op: str) -> bool:
        t = self.peek()
        return t.kind == "op" and t.value == op

    def at_nl(self) -> bool:
        return self.peek().kind == "nl"

    def eat_kw(self, kw: str) -> bool:
        if self.at_kw(kw):
            self.next()
            return True
        return False

    def eat_op(self, op: str) -> bool:
        if self.at_op(op):
            self.next()
            return True
        return False

    def expect_kw(self, kw: str) -> None:
        if not self.eat_kw(kw):
            t = self.peek()
            raise ParseError(f"line {t.line}: expected {kw!r}, got {t.value!r}")

    def expect_op(self, op: str) -> None:
        if not self.eat_op(op):
            t = self.peek()
            raise ParseError(f"line {t.line}: expected {op!r}, got {t.value!r}")

    def expect_ident(self) -> str:
        t = self.peek()
        if t.kind != "id":
            raise ParseError(f"line {t.line}: expected identifier, got {t.value!r}")
        self.next()
        return str(t.value)

    def skip_nl(self) -> None:
        while self.at_nl():
            self.next()

    # ------------------------------------------------------------ 语句
    def parse_program(self) -> List[Stmt]:
        stmts: List[Stmt] = []
        self.skip_nl()
        while self.peek().kind != "eof":
            stmts.append(self.parse_stmt())
            self.skip_nl()
        return stmts

    def parse_stmt(self) -> Stmt:
        t = self.peek()
        if t.kind == "kw":
            if t.value == "def":
                return self.parse_def()
            if t.value == "let":
                self.next()
                name = self.expect_ident()
                self.expect_op("=")
                value = self.parse_expr()
                return Let(name, value)
            if t.value == "return":
                self.next()
                return Return(self.parse_expr())
            if t.value == "print":
                self.next()
                return Print(self.parse_expr())
            if t.value == "if":
                self.next()
                cond = self.parse_expr()
                self.expect_kw("then")
                body = self.parse_block(("fi",))
                self.expect_kw("fi")
                return If(cond, body)
            if t.value == "while":
                self.next()
                cond = self.parse_expr()
                self.expect_kw("do")
                body = self.parse_block(("done",))
                self.expect_kw("done")
                return While(cond, body)
        # IDENT '=' expr / IDENT . IDENT = expr / 表达式语句
        if t.kind == "id" and self.peek(1).kind == "op" and self.peek(1).value == "=":
            self.next()
            self.next()
            return Assign(str(t.value), self.parse_expr())
        if (
            t.kind == "id"
            and self.peek(1).kind == "op"
            and self.peek(1).value == "."
            and self.peek(2).kind == "id"
            and self.peek(3).kind == "op"
            and self.peek(3).value == "="
        ):
            self.next()
            self.next()
            field = self.expect_ident()
            self.expect_op("=")
            return FieldAssign(str(t.value), field, self.parse_expr())
        expr = self.parse_expr()
        if isinstance(expr, Call):
            return CallStmt(expr.func, expr.args)
        return ExprStmt(expr)

    def parse_block(self, stop_words) -> List[Stmt]:
        stmts: List[Stmt] = []
        while True:
            self.skip_nl()
            t = self.peek()
            if t.kind == "eof":
                return stmts
            if t.kind == "kw" and t.value in stop_words:
                return stmts
            stmts.append(self.parse_stmt())

    def parse_def(self) -> FuncDef:
        self.expect_kw("def")
        name = self.expect_ident()
        self.expect_op("(")
        params: List[str] = []
        if not self.at_op(")"):
            while True:
                params.append(self.expect_ident())
                if not self.eat_op(","):
                    break
        self.expect_op(")")
        body = self.parse_block(("end",))
        self.expect_kw("end")
        fn = FuncDef(name, params, body)
        registry.register(fn)
        return fn

    # ------------------------------------------------------------ 表达式
    def parse_expr(self):
        return self.parse_cmp()

    def parse_cmp(self):
        left = self.parse_add()
        while self.peek().kind == "op" and self.peek().value in ("==", "!=", "<", ">", "<=", ">="):
            op = self.next().value
            left = Bin(op, left, self.parse_add())
        return left

    def parse_add(self):
        left = self.parse_mul()
        while True:
            if self.at_op("+"):
                self.next()
                left = Bin("+", left, self.parse_mul())
            elif self.at_op("-"):
                self.next()
                left = Bin("-", left, self.parse_mul())
            else:
                return left

    def parse_mul(self):
        left = self.parse_unary()
        while self.at_op("*"):
            self.next()
            left = Bin("*", left, self.parse_unary())
        return left

    def parse_unary(self):
        return self.parse_postfix()

    def parse_postfix(self):
        node = self.parse_primary()
        while True:
            if self.at_op("."):
                self.next()
                node = Attr(node, self.expect_ident())
            elif self.at_op("["):
                self.next()
                idx = self.parse_expr()
                self.expect_op("]")
                node = Index(node, idx)
            else:
                return node

    def parse_primary(self):
        t = self.peek()
        if t.kind == "num":
            self.next()
            return Num(int(t.value))
        if t.kind == "kw" and t.value == "new":
            self.next()
            type_name = self.expect_ident()
            self.expect_op("(")
            args = self.parse_args()
            return New(type_name, args)
        if t.kind == "op" and t.value == "[":
            self.next()
            items = self.parse_list_items()
            return ListLit(items)
        if t.kind == "op" and t.value == "(":
            self.next()
            e = self.parse_expr()
            self.expect_op(")")
            return e
        if t.kind == "id":
            name = self.expect_ident()
            if self.at_op("("):
                self.next()
                args = self.parse_args()
                return Call(Name(name), args)
            return Name(name)
        raise ParseError(f"line {t.line}: unexpected token {t.value!r}")

    def parse_list_items(self) -> List:
        items: List = []
        if self.at_op("]"):
            self.next()
            return items
        while True:
            items.append(self.parse_expr())
            if self.eat_op(","):
                continue
            self.expect_op("]")
            return items

    def parse_args(self, allow_empty: bool = False) -> List:
        args: List = []
        if self.at_op(")"):
            self.next()
            return args
        while True:
            args.append(self.parse_expr())
            if self.eat_op(","):
                continue
            self.expect_op(")")
            return args


def parse_program(src: str) -> List[Stmt]:
    registry.clear()
    return Parser(tokenize(src)).parse_program()
