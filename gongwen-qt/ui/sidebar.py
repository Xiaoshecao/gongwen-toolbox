# -*- coding: utf-8 -*-
"""左侧竖排菜单：搜索框 + 分组 + 条目；底部常驻「关于」。

保持对外 API：currentChanged(int) / aboutClicked() 信号，select() / names()。
新增：顶部搜索框（QLineEdit），输入即时过滤可见条目，Esc 清空。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QFrame, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from . import theme


class _SearchLine(QLineEdit):
    """Esc 清空搜索框（清空后 textChanged 会自动把过滤结果复位）。"""

    def keyPressEvent(self, ev):  # noqa: N802
        if ev.key() == Qt.Key_Escape:
            if self.text():
                self.clear()
            else:
                self.textChanged.emit(self.text())
            ev.accept()
            return
        super().keyPressEvent(ev)


class Sidebar(QFrame):
    currentChanged = Signal(int)
    aboutClicked = Signal()

    def __init__(self, spec: list[tuple[str, list[str]]], parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(208)
        self._names: list[str] = []
        # 每个分组：(分组标题控件或 None, 该组按钮列表)，供过滤时整体显隐
        self._sections: list[tuple[QLabel | None, list[QPushButton]]] = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # —— 顶部搜索框（用裸布局而非 QWidget 包裹，避免灰色底板） ——
        sl = QVBoxLayout()
        sl.setContentsMargins(10, 10, 10, 4)
        sl.setSpacing(0)
        self.search_box = _SearchLine()
        self.search_box.setObjectName("NavSearch")
        self.search_box.setPlaceholderText("搜索功能…（Esc 清空）")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(self._apply_filter)
        sl.addWidget(self.search_box)
        outer.addLayout(sl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("NavBody")
        lay = QVBoxLayout(body)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(2)

        idx = 0
        for group, names in spec:
            label = None
            buttons: list[QPushButton] = []
            if group and len(names) > 1:
                # 单个页面的分组不再重复打标题，避免「公文排版」在侧栏出现两次
                label = QLabel(group)
                label.setObjectName("NavGroup")
                lay.addWidget(label)
            for name in names:
                b = QPushButton(name)
                b.setObjectName("NavItem")
                b.setCheckable(True)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, i=idx: self._pick(i))
                self._group.addButton(b, idx)
                lay.addWidget(b)
                self._names.append(name)
                buttons.append(b)
                idx += 1
            self._sections.append((label, buttons))
        lay.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        bottom = QFrame()
        bottom.setObjectName("SidebarBottom")
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(8, 6, 8, 10)
        bl.setSpacing(0)
        self.btn_about = QPushButton("关于")
        self.btn_about.setObjectName("NavAbout")
        self.btn_about.setCursor(Qt.PointingHandCursor)
        self.btn_about.clicked.connect(self.aboutClicked.emit)
        bl.addWidget(self.btn_about)
        outer.addWidget(bottom)

    # ---- 过滤 ----
    def _apply_filter(self, text: str) -> None:
        q = (text or "").strip().lower()
        for label, buttons in self._sections:
            any_visible = False
            for b in buttons:
                vis = (q in b.text().lower()) if q else True
                b.setVisible(vis)
                if vis:
                    any_visible = True
            if label is not None:
                label.setVisible(any_visible if q else True)

    def visible_names(self) -> list[str]:
        """当前实际可见的条目名（供自检/调试）。"""
        return [b.text() for _label, buttons in self._sections
                for b in buttons if not b.isHidden()]

    # ---- API ----
    def names(self) -> list[str]:
        return list(self._names)

    def select(self, key) -> None:
        if isinstance(key, str):
            key = self._names.index(key)
        btn = self._group.button(int(key))
        if btn is not None:
            btn.setChecked(True)
            self.currentChanged.emit(int(key))

    def _pick(self, i: int) -> None:
        self.currentChanged.emit(i)
