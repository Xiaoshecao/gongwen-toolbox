# -*- coding: utf-8 -*-
"""从已保存名单里挑条目的对话框（Qt 版）。

名单来源是「材料上交」页保存的当前名单（gwtyper.core.villages.load_names）
和常用名单（list_presets / load_preset）；本模块只做两件事：

* 把一行一条的条目挑出来（搜索、全选、勾选、计数）；
* 把条目按表种拆成字段（签到表 姓名/单位/职务，交接单 材料名称/份数/备注）。

文件读写不在这里做，方便单测不碰用户数据。
"""
from __future__ import annotations

import re
import unicodedata

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)

SEP = re.compile(r"[、,，\t]+")

KIND_TITLES = {"sign": "会议签到表", "hand": "材料交接单"}
# 映射规则：有分隔符时按顺序取；只有一个字段时，签到表算「单位」，交接单算「材料名称」。
FIELDS = {
    "sign": ("姓名", "单位", "职务"),
    "hand": ("材料名称", "份数", "备注"),
}
# 预览列与 formdoc 实际产物保持一致：formdoc 每行只填第一个合并列，
# 职务/签名/备注列留空（后面要分列，得另开卡改 formdoc）。
DOC_HEADS = {
    "sign": ("序号", "姓名 / 单位", "职务", "签名", "备注"),
    "hand": ("序号", "材料名称", "份数", "备注"),
}
# 预览列宽（按等宽字体的半角字符计，中文按 2 格算）
_WIDTHS = {
    "sign": (5, 30, 12, 10, 12),
    "hand": (5, 30, 8, 20),
}


def split_entry(text: str) -> list[str]:
    """把一行按「、，, 制表符」拆成字段，去掉空白项。"""
    return [x.strip() for x in SEP.split(str(text or "")) if x.strip()]


def map_entry(kind: str, text: str) -> dict[str, str]:
    """把一行条目映射成表里各字段。

    * 签到表：`张三、党政办、主任` → 姓名/单位/职务；
    * 交接单：`会议记录本、2 份、党政办` → 材料名称/份数/备注；
    * 没有分隔符时：签到表整条算「单位」（姓名留空），交接单整条算「材料名称」。
    """
    fields = FIELDS.get(kind, FIELDS["sign"])
    parts = split_entry(text)
    if len(parts) == 1:
        if kind == "sign":
            parts = ["", parts[0]]
        else:
            parts = [parts[0]]
    out = {}
    for i, name in enumerate(fields):
        out[name] = parts[i] if i < len(parts) else ""
    # 多出来的部分并进最后一项（比如职务里还写了「兼…」）
    if len(parts) > len(fields):
        out[fields[-1]] = "、".join(parts[len(fields) - 1:])
    return out


def doc_row(kind: str, text: str) -> str:
    """给 formdoc 的一行文本：把映射后的非空字段用「 / 」连起来。

    formdoc 的签到表只有「姓名 / 单位」一个合并列、交接单只有「材料名称」一列，
    所以不拆单元格，但顺序与字段语义仍按映射走。
    """
    m = map_entry(kind, text)
    if kind == "sign":
        vals = [m["姓名"], m["单位"], m["职务"]]
    else:
        vals = [m["材料名称"], m["份数"], m["备注"]]
    return " / ".join(v.strip() for v in vals if v.strip())


def row_for_doc(kind: str, text: str) -> str:
    """旧名字，保留给早期调用方，等价于 doc_row。"""
    return doc_row(kind, text)


def _display_width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in s)


def _pad(s: str, width: int) -> str:
    """按显示宽度补空格，保证中文列也能对齐。"""
    s = str(s or "")
    gap = max(0, width - _display_width(s))
    return s + " " * gap


def preview_text(kind: str, entries: list[str]) -> str:
    """预览用的分栏文本：列与 formdoc 产物一致，第一列「序号」，第二列是合并列。"""
    heads = DOC_HEADS.get(kind, DOC_HEADS["sign"])
    widths = _WIDTHS.get(kind, _WIDTHS["sign"])
    lines = ["  ".join(_pad(h, w) for h, w in zip(heads, widths)).rstrip()]
    for i, entry in enumerate(entries, 1):
        vals = [str(i), doc_row(kind, entry)] + [""] * (len(heads) - 2)
        lines.append("  ".join(_pad(v, w) for v, w in zip(vals, widths)).rstrip())
    return "\n".join(lines)


class RosterPickerDialog(QDialog):
    """搜索 + 全选/全不选 + 复选框列表 + 已选计数的名单选择框。"""

    def __init__(self, parent=None, entries: list[str] | None = None,
                 kind: str = "sign", source_label: str = ""):
        super().__init__(parent)
        self.kind = kind if kind in FIELDS else "sign"
        name = source_label or KIND_TITLES.get(self.kind, "")
        self.setWindowTitle(f"从已保存名单选择 · {name}")
        self.resize(560, 640)

        lay = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索…（姓名 / 单位 / 材料 / 任意字段）")
        self.search.setClearButtonEnabled(True)
        lay.addWidget(self.search)

        tip = QLabel("勾选要放进表里的条目；搜索只影响显示，勾选状态保留。")
        tip.setObjectName("Hint")
        lay.addWidget(tip)

        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        lay.addWidget(self.list, 1)

        bar = QHBoxLayout()
        self.btn_all = QPushButton("全选")
        self.btn_none = QPushButton("全不选")
        self.btn_all.setToolTip("勾选当前搜索结果里的全部条目")
        self.btn_none.setToolTip("取消勾选当前搜索结果里的全部条目")
        self.count = QLabel("已选 0 / 共 0")
        bar.addWidget(self.btn_all)
        bar.addWidget(self.btn_none)
        bar.addStretch(1)
        bar.addWidget(self.count)
        lay.addLayout(bar)

        foot = QHBoxLayout()
        foot.addStretch(1)
        self.btn_ok = QPushButton("确定")
        self.btn_ok.setObjectName("Primary")
        self.btn_cancel = QPushButton("取消")
        foot.addWidget(self.btn_ok)
        foot.addWidget(self.btn_cancel)
        lay.addLayout(foot)

        self.search.textChanged.connect(self.set_filter)
        self.list.itemChanged.connect(lambda *_: self._refresh_count())
        self.btn_all.clicked.connect(lambda: self.check_all(True))
        self.btn_none.clicked.connect(lambda: self.check_all(False))
        self.btn_ok.clicked.connect(self.accept)
        self.btn_cancel.clicked.connect(self.reject)
        self.set_entries(entries or [])

    # ---------------------------------------------------------------- 数据
    def set_entries(self, entries: list[str]) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        for entry in entries:
            text = str(entry or "").strip()
            if not text:
                continue
            it = QListWidgetItem(text)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            it.setToolTip(self._describe(text))
            self.list.addItem(it)
        self.list.blockSignals(False)
        self._refresh_count()

    def _describe(self, text: str) -> str:
        m = map_entry(self.kind, text)
        fields = FIELDS.get(self.kind, FIELDS["sign"])
        bits = [f"{f}：{m[f]}" for f in fields if m.get(f)]
        return "  ".join(bits) or text

    def entries(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())]

    def filtered_entries(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())
                if not self.list.item(i).isHidden()]

    def set_filter(self, text: str) -> int:
        q = (text or "").strip().lower()
        shown = 0
        for i in range(self.list.count()):
            it = self.list.item(i)
            hit = (not q) or q in it.text().lower() or q in self._describe(it.text()).lower()
            it.setHidden(not hit)
            shown += hit
        self._refresh_count()
        return shown

    def check_all(self, checked: bool = True) -> None:
        """勾选/取消当前可见（未被搜索过滤掉）的条目。"""
        self.list.blockSignals(True)
        for i in range(self.list.count()):
            it = self.list.item(i)
            if not it.isHidden():
                it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.list.blockSignals(False)
        self._refresh_count()

    def selected_entries(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]

    def selected_count(self) -> int:
        return len(self.selected_entries())

    def _refresh_count(self) -> None:
        total = self.list.count()
        n = self.selected_count()
        self.count.setText(f"已选 {n} / 共 {total}")
        self.btn_ok.setEnabled(n > 0)
        self.btn_ok.setToolTip("" if n else "没有勾选任何条目；取消不会改动原名单")

    def accept(self) -> None:  # noqa: D102
        if self.selected_count() == 0:
            return
        super().accept()
