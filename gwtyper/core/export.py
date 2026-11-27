# -*- coding: utf-8 -*-
"""检查结果导出：Excel / CSV。

数据形状固定为 ``[(源文件路径, [Finding, ...]), ...]``，与界面上
「检查结果」列表一致。逻辑从 gongwen-qt 的导出实现搬过来，界面只负责
选路径和弹提示，真正的写表动作在纯库里完成。
"""
from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .model import ROLE_CN
from .report import LEVEL_CN

HEAD = ["文件", "等级", "位置", "角色", "检查项", "现在", "应为"]
WIDTHS = (34, 8, 10, 14, 16, 42, 42)


def _rows(groups: Iterable[tuple[Any, list[Any]]]):
    """逐行产出一张平面表的内容；无问题的文件也占一行，便于统计。"""
    for fp, fs in groups:
        nm = Path(fp).name
        if not fs:
            yield [nm, "无问题", "", "", "", "", ""]
            continue
        for fd in fs:
            loc = f"第{fd.index + 1}段" if fd.index is not None else "整篇"
            yield [nm, LEVEL_CN.get(fd.level, fd.level), loc,
                   ROLE_CN.get(fd.role, fd.role), fd.field, fd.actual, fd.expected]


def _ensure_parent(path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def findings_xlsx(path: str | Path, groups) -> str:
    """把检查结果写成 xlsx：表头加粗居中、冻结首行、自动筛选。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    p = _ensure_parent(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "检查结果"
    ws.append(HEAD)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal="center")
    for row in _rows(groups):
        ws.append(row)
    for col, w in zip("ABCDEFG", WIDTHS):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:G{max(1, ws.max_row)}"
    wb.save(str(p))
    return str(p)


def findings_csv(path: str | Path, groups) -> str:
    """同一份数据写成带 BOM 的 UTF-8 CSV，Excel 直接打开不乱码。"""
    p = _ensure_parent(path)
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        for row in _rows(groups):
            w.writerow(row)
    return str(p)
