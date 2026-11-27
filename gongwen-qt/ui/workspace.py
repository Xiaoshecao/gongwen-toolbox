# -*- coding: utf-8 -*-
"""工作区：把几个独立页面收进一个 QTabWidget 多页签。

子页由调用方创建后传入，本模块不改子页自身代码。
"""
from __future__ import annotations

from PySide6.QtWidgets import QTabWidget, QWidget


class WorkspacePage(QTabWidget):
    """多页签工作区容器；tabs = [(标题, 子页 widget), ...]。"""

    def __init__(self, tabs=None, parent=None):
        super().__init__(parent)
        self.setObjectName("WorkspacePage")
        self.setDocumentMode(True)
        for title, widget in (tabs or []):
            self.addTab(widget, title)
