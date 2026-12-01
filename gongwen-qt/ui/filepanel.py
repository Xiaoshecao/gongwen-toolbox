# -*- coding: utf-8 -*-
"""通用小部件：卡片 + 可拖拽的文件列表面板。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QListWidget,
                               QListWidgetItem, QMenu, QPushButton,
                               QVBoxLayout, QWidget)


def card(title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("Card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    if title:
        h = QLabel(title)
        h.setObjectName("H2")
        lay.addWidget(h)
    return f, lay


def hint(text: str = "") -> QLabel:
    lb = QLabel(text)
    lb.setObjectName("Hint")
    lb.setWordWrap(True)
    return lb


class _EmptyList(QListWidget):
    """空列表时在正中画一句引导，而不是只留一片空白（UX 报告 P1-3）。"""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._empty_text = text

    def paintEvent(self, ev):  # noqa: N802
        super().paintEvent(ev)
        if self.count():
            return
        from PySide6.QtCore import QRect, Qt as _Qt
        from PySide6.QtGui import QColor, QPainter
        from .theme import C
        p = QPainter(self.viewport())
        p.setPen(QColor(C["text3"]))
        r = QRect(12, 12, max(40, self.viewport().width() - 24),
                  max(40, self.viewport().height() - 24))
        p.drawText(r, _Qt.AlignCenter | _Qt.TextWordWrap, self._empty_text)
        p.end()


class FilePanel(QWidget):
    """左栏：文件列表 + 添加文件/文件夹/清空。支持拖入。"""

    changed = Signal()

    def __init__(self, title="文件", accept=None, multiple=True, parent=None):
        super().__init__(parent)
        self.files: list[Path] = []
        self._accept = accept  # 可调用：path -> bool
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        bar = QHBoxLayout()
        h = QLabel(title)
        h.setObjectName("H2")
        bar.addWidget(h)
        bar.addStretch(1)
        self.btn_add = QPushButton("添加文件…")
        self.btn_dir = QPushButton("添加文件夹…")
        bar.addWidget(self.btn_add)
        bar.addWidget(self.btn_dir)
        lay.addLayout(bar)

        # 删除/清空单放一行，免得四个按钮把左侧栏挤宽（别的页面也用这个面板）
        bar2 = QHBoxLayout()
        bar2.addStretch(1)
        self.btn_del = QPushButton("删除选中")
        self.btn_del.setToolTip("把选中的文件从列表里拿掉（磁盘上的原件不动）；也可以按 Delete 或右键移除")
        self.btn_clear = QPushButton("清空")
        bar2.addWidget(self.btn_del)
        bar2.addWidget(self.btn_clear)
        lay.addLayout(bar2)

        self.setAcceptDrops(True)
        self.list = _EmptyList("这里还没有文件\n点上方「添加文件…」，或把文件直接拖进来")
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection if multiple
                                   else QAbstractItemView.SingleSelection)
        self.list.setAcceptDrops(True)
        self.list.setDragDropMode(QAbstractItemView.DropOnly)
        self.list.viewport().setAcceptDrops(True)
        lay.addWidget(self.list, 1)
        self.lbl = hint("0 个文件")
        lay.addWidget(self.lbl)

        self.btn_add.clicked.connect(self.add_files)
        self.btn_dir.clicked.connect(self.add_folder)
        self.btn_del.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear)
        # Delete 键只在本列表里生效；右键也能移除 / 清空
        self._sc_del = QShortcut(QKeySequence.Delete, self.list)
        self._sc_del.setContext(Qt.WidgetShortcut)
        self._sc_del.activated.connect(self.remove_selected)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)

    # --- 拖放 ---
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [Path(u.toLocalFile()) for u in ev.mimeData().urls() if u.isLocalFile()]
        self._add(paths)
        ev.acceptProposedAction()

    # --- 操作 ---
    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择文件", "", "所有文件 (*)")
        self._add([Path(p) for p in paths])

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if d:
            self._add(sorted(p for p in Path(d).rglob("*") if p.is_file()))

    def _add(self, paths):
        for p in paths:
            try:
                if not p.is_file():
                    continue
                if self._accept and not self._accept(p):
                    continue
                if p not in self.files:
                    self.files.append(p)
            except OSError:
                continue
        self.refresh()

    def set_files(self, paths):
        self._add([Path(p) for p in paths])

    def clear(self):
        self.files.clear()
        self.refresh()

    def remove_selected(self):
        """把选中的文件从列表里拿掉（磁盘上的原件不动）。"""
        rows = sorted(self.list.row(i) for i in self.list.selectedItems())
        if not rows:
            return
        for r in reversed(rows):
            if 0 <= r < len(self.files):
                self.files.pop(r)
        self.refresh()

    def _menu(self, pos):
        if not self.files:
            return
        m = QMenu(self)
        rows = self.list.selectedItems()
        a1 = m.addAction(f"移除选中的 {len(rows)} 个" if rows else "移除")
        a1.setEnabled(bool(rows))
        a1.triggered.connect(self.remove_selected)
        m.addSeparator()
        a2 = m.addAction("清空")
        a2.triggered.connect(self.clear)
        m.exec(self.list.mapToGlobal(pos))

    def selected_or_all(self) -> list[Path]:
        sel = [self.list.row(i) for i in self.list.selectedItems()]
        return [self.files[i] for i in sorted(sel)] if sel else list(self.files)

    def refresh(self):
        self.list.clear()
        for p in self.files:
            it = QListWidgetItem(p.name)
            it.setToolTip(str(p))
            self.list.addItem(it)
        self.lbl.setText(f"{len(self.files)} 个文件")
        self.changed.emit()


def accept_suffix(exts) -> "callable":
    exts = {e.lower() for e in exts}

    def _ok(p: Path) -> bool:
        return p.suffix.lower() in exts
    return _ok


class _Dropper(QObject):
    """给任意控件（列表、标签、空白区）装拖放：拖进来的文件交给 on_paths。"""

    def __init__(self, target, on_paths, accept=None):
        super().__init__(target)
        self.on_paths = on_paths
        self.accept = accept

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.DragEnter:
            md = ev.mimeData()
            if md.hasUrls() and any(u.isLocalFile() for u in md.urls()):
                ev.acceptProposedAction()
                return True
        elif t == QEvent.DragMove:
            if ev.mimeData().hasUrls():
                ev.acceptProposedAction()
                return True
        elif t == QEvent.Drop:
            paths = [Path(u.toLocalFile()) for u in ev.mimeData().urls() if u.isLocalFile()]
            if self.accept:
                paths = [p for p in paths if self.accept(p)]
            if paths:
                self.on_paths(paths)
            ev.acceptProposedAction()
            return True
        return False


def make_droppable(widget, on_paths, accept=None):
    """把 widget 变成拖放目标；对 QAbstractScrollArea 连 viewport 一起装。"""
    d = _Dropper(widget, on_paths, accept)
    widget.setAcceptDrops(True)
    widget.installEventFilter(d)
    vp = widget.viewport() if hasattr(widget, "viewport") else None
    if vp is not None:
        vp.setAcceptDrops(True)
        vp.installEventFilter(d)
    widget._dropper = d  # 防止被垃圾回收
    return d
