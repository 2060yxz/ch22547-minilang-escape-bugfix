"""MiniLang 词法分析器（原创合成）。

逐行切分：每行一条语句，行尾以 ``nl`` token 表示；块由关键字终止
（``def ... end`` / ``if ... then ... fi`` / ``while ... do ... done``）。
"""

from dataclasses import dataclass
from typing import List

KEYWORDS = {
    "def",
    "end",
    "let",
    "return",
    "if",
    "then",
    "fi",
    "while",
    "do",
    "done",
    "print",
    "new",
}


class LexError(Exception):
    pass


@dataclass
class Token:
    kind: str  # 'kw' | 'id' | 'num' | 'op' | 'nl' | 'eof'
    value: object
    line: int


def tokenize(src: str) -> List[Token]:
    toks: List[Token] = []
    lines = src.split("\n")
    for lineno, raw in enumerate(lines, start=1):
        line = raw.split("#")[0]
        i = 0
        n = len(line)
        produced = False
        while i < n:
            ch = line[i]
            if ch in " \t\r":
                i += 1
                continue
            if ch.isalpha() or ch == "_":
                j = i
                while j < n and (line[j].isalnum() or line[j] == "_"):
                    j += 1
                word = line[i:j]
                toks.append(Token("kw" if word in KEYWORDS else "id", word, lineno))
                i = j
                produced = True
                continue
            if ch.isdigit():
                j = i
                while j < n and line[j].isdigit():
                    j += 1
                toks.append(Token("num", int(line[i:j]), lineno))
                i = j
                produced = True
                continue
            two = line[i : i + 2]
            if two in ("==", "!=", "<=", ">="):
                toks.append(Token("op", two, lineno))
                i += 2
                produced = True
                continue
            if ch in "(){}[],.;=+-*<>":
                toks.append(Token("op", ch, lineno))
                i += 1
                produced = True
                continue
            raise LexError(f"line {lineno}: unexpected character {ch!r}")
        toks.append(Token("nl", None, lineno))
    toks.append(Token("eof", None, len(lines) + 1))
    return toks
