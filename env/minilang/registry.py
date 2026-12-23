"""已定义函数的全局登记表（原创合成）。

逃逸分析需要知道「被调用者是不是本文件内可静态分析的函数」，
解析器每遇到一个 ``def`` 就登记到这里。
"""

from typing import Dict

from .ast import FuncDef

FUNCTIONS: Dict[str, FuncDef] = {}


def register(fn: FuncDef) -> None:
    FUNCTIONS[fn.name] = fn


def lookup(name: str):
    return FUNCTIONS.get(name)


def clear() -> None:
    FUNCTIONS.clear()
