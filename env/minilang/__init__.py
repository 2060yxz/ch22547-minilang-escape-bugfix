"""MiniLang —— 一个用于「编译器/解释器 · Bug Fixing」评测题的小型教学语言。

包含：词法分析、递归下降解析、逃逸分析（escape analysis）与带对象槽位复用的
解释器。本包代码全部为本评测题原创合成，许可证见 materials/LICENSE.md。
"""

from .lexer import tokenize
from .parser import parse_program
from .interp import Interp, RunResult

__all__ = ["tokenize", "parse_program", "Interp", "RunResult"]
