# -*- coding: utf-8 -*-
"""统一的输出文件命名。

排版/转换产物叫什么，只在这一处定义，避免各模块各写一套字面量。
"""
from __future__ import annotations

import os
from pathlib import Path


def final_docx(stem: str) -> str:
    """按规则排版后的 Word 文件名。"""
    return f"{stem}-排版后.docx"


def final_pdf(stem: str) -> str:
    """按规则排版后的 PDF 文件名。"""
    return f"{stem}-排版后.pdf"


def table_docx(stem: str) -> str:
    """表格排版后的 Word 文件名。"""
    return f"{stem}-表格排版.docx"


def unique(path: str | os.PathLike) -> str:
    """文件已存在时加 (1)(2)… 后缀，扩展名保持不变。

    例：a.docx 已存在 → a(1).docx；a(1).docx 也存在 → a(2).docx。
    目录没有扩展名时同样按整名处理。
    """
    p = Path(path)
    if not p.exists():
        return str(p)
    n = 1
    while True:
        cand = p.with_name(f"{p.stem}({n}){p.suffix}")
        if not cand.exists():
            return str(cand)
        n += 1
