"""Подсветка C в палитре VS Code Dark+: токены по подстрокам, покраска глифов Text."""
from __future__ import annotations

import re

from manim import Text

VSCODE = {
    "preproc": "#C586C0",
    "include": "#CE9178",
    "keyword": "#569CD6",
    "type": "#4EC9B0",
    "func": "#DCDCAA",
    "string": "#CE9178",
    "number": "#B5CEA8",
    "const": "#B5CEA8",
    "ident": "#9CDCFE",
    "punct": "#D4D4D4",
}

KEYWORDS = {
    "int", "void", "char", "long", "unsigned", "for", "while", "if", "else", "return",
    "sizeof", "static", "const", "_Atomic", "NULL",
}
TYPES = {"pthread_t", "size_t", "pthread_mutex_t", "pthread_attr_t"}
CONSTANTS = {
    "memory_order_relaxed", "memory_order_acquire", "memory_order_release",
    "memory_order_acq_rel", "memory_order_seq_cst", "PTHREAD_MUTEX_INITIALIZER",
}

_TOKEN_RE = re.compile(
    r"(?P<preproc>#\s*[A-Za-z_]+)"
    r"|(?P<include><[^>]*>)"
    r"|(?P<string>\"(?:\\.|[^\"\\])*\")"
    r"|(?P<number>\b\d+\b)"
    r"|(?P<ident>[A-Za-z_]\w*)"
    r"|(?P<punct>[^\sA-Za-z_0-9])"
)


def tokenize(text: str) -> list[tuple[int, int, str]]:
    """Неперекрывающиеся (start, end, kind) по тексту строки; пробелы пропускаются."""
    tokens = []
    for m in _TOKEN_RE.finditer(text):
        kind = m.lastgroup
        if kind == "ident":
            word = m.group()
            if word in KEYWORDS:
                kind = "keyword"
            elif word in TYPES:
                kind = "type"
            elif word in CONSTANTS:
                kind = "const"
            elif text[m.end():].lstrip().startswith("("):
                kind = "func"
        tokens.append((m.start(), m.end(), kind))
    return tokens


def spans(line: Text, start: int, end: int) -> list:
    """Глифы Text (со скрытым якорем на позиции 0) для plain[start:end], без пробелов."""
    plain = line.plain
    j = start + 1 - plain.count(" ", 0, start)
    out = []
    for pos in range(start, end):
        if plain[pos] == " ":
            continue
        out.append(line.chars[j])
        j += 1
    return out


def paint(line: Text) -> Text:
    """Красит глифы строки кода по токенам; возвращает ту же Text."""
    for start, end, kind in tokenize(line.plain):
        color = VSCODE[kind]
        for g in spans(line, start, end):
            g.set_color(color)
    return line
