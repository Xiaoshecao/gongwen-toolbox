# -*- coding: utf-8 -*-
"""文档拆分 / 合并：多份材料合成一个 PDF；一个 PDF 拆成多份。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QProgressBar, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from gwtyper.core import convert as cv
from gwtyper.core import pdf_engine as pe
from gwtyper.core import sysenv

from ui import feedback
from ui.filepanel import FilePanel, accept_suffix, hint, make_droppable
from ui.strings import confirm, friendly

DOC_EXT = {".docx", ".doc", ".wps", ".rtf", ".pdf",
           ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


# 待 core/naming.py：输出命名统一从这里出
def _extract_name(stem: str) -> str:
    return f"{stem}-提取.pdf"


def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("Card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    h = QLabel(title)
    h.setObjectName("H2")
    lay.addWidget(h)
    return f, lay


class MergeWorker(QThread):
    progress = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, files, out, bookmarks=True, parent=None):
        super().__init__(parent)
        self.files, self.out, self.bookmarks = files, out, bookmarks
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            def _p(msg):
                if self._cancel:
                    raise RuntimeError("已取消")
                self.progress.emit(str(msg))
            made = cv.merge_many(
                self.files, self.out, bookmarks=self.bookmarks, progress=_p)
            self.done.emit(made[0] if made else self.out)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class SplitWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, src, out_dir, mode, every=1, pages="", parent=None):
        super().__init__(parent)
        self.src, self.out_dir, self.mode = src, out_dir, mode
        self.every, self.pages = every, pages

    def run(self):
        try:
            if self.mode == "every":
                made = pe.split_pdf(self.src, self.out_dir, self.every)
            elif self.mode == "one":
                made = pe.split_pdf(self.src, self.out_dir, 1)
            else:  # range
                total = pe.pdf_page_count(self.src)
                spec = (self.pages or f"1-{total}").strip()
                out = str(Path(self.out_dir) / _extract_name(Path(self.src).stem))
                pe.extract_pages(self.src, out, spec)
                made = [out]
            self.done.emit(f"生成 {len(made)} 个文件")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class SplitMergePage(QWidget):
    """which="both" 合并+拆分并排；"merge" 只留合并；"split" 只留拆分。"""

    def __init__(self, parent=None, which="both"):
        super().__init__(parent)
        self.which = which
        self.worker = None
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # ---------------- 合并 ----------------
        left, ll = _card("合并成一个 PDF")
        ll.addWidget(hint("把几份材料按上面的顺序合成一个 PDF。Word/图片会先转 PDF，PDF 直接拼；可以每份生成一个书签。"))
        self.merge_panel = FilePanel("要合并的文件", accept=accept_suffix(DOC_EXT))
        ll.addWidget(self.merge_panel, 1)
        row = QHBoxLayout()
        row.addWidget(QLabel("输出文件"))
        self.merge_name = QLineEdit("合并结果")
        row.addWidget(self.merge_name, 1)
        row.addWidget(QLabel(".pdf"))
        ll.addLayout(row)
        self.chk_book = QCheckBox("给每份材料加书签（用文件名）")
        self.chk_book.setChecked(True)
        ll.addWidget(self.chk_book)
        self.merge_pb = QProgressBar()
        self.merge_pb.setVisible(False)
        ll.addWidget(self.merge_pb)
        self.merge_status = QLabel("先把要合并的文件拖进来")
        self.merge_status.setObjectName("Hint")
        self.merge_status.setWordWrap(True)
        ll.addWidget(self.merge_status)
        self.btn_merge = QPushButton("合并并导出 PDF")
        self.btn_merge.setObjectName("Primary")
        ll.addWidget(self.btn_merge)
        self.btn_merge_cancel = QPushButton("取消合并")
        self.btn_merge_cancel.setVisible(False)
        ll.addWidget(self.btn_merge_cancel)
        self._left = left
        root.addWidget(left, 1)

        # ---------------- 拆分 ----------------
        right, rl = _card("拆分 / 提取页面")
        rl.addWidget(hint("把一个 PDF 拆成多份，或者只把其中几页抽出来。拖一个 PDF 进来即可。"))
        self.split_panel = FilePanel("要拆分的 PDF", accept=accept_suffix({".pdf"}), multiple=False)
        rl.addWidget(self.split_panel, 1)
        r1 = QHBoxLayout()
        r1.addWidget(QLabel("怎么拆"))
        self.mode = QComboBox()
        self.mode.addItem("每 N 页一份", "every")
        self.mode.addItem("每页一份", "one")
        self.mode.addItem("提取指定页码", "range")
        r1.addWidget(self.mode, 1)
        rl.addLayout(r1)
        r2 = QHBoxLayout()
        self.lbl_every = QLabel("每")
        r2.addWidget(self.lbl_every)
        self.spin_every = QSpinBox()
        self.spin_every.setRange(1, 999)
        self.spin_every.setValue(10)
        r2.addWidget(self.spin_every)
        self.lbl_pages = QLabel("页")
        r2.addWidget(self.lbl_pages)
        r2.addSpacing(12)
        self.lbl_range = QLabel("页码")
        r2.addWidget(self.lbl_range)
        self.ed_pages = QLineEdit("1-3,5")
        r2.addWidget(self.ed_pages, 1)
        rl.addLayout(r2)
        r3 = QHBoxLayout()
        r3.addWidget(QLabel("保存到"))
        self.out_edit = QLineEdit(str(Path(sysenv.export_dir()) / "拆分结果"))
        r3.addWidget(self.out_edit, 1)
        self.btn_browse = QPushButton("浏览…")
        r3.addWidget(self.btn_browse)
        rl.addLayout(r3)
        self.split_status = QLabel("拖一个 PDF 进来")
        self.split_status.setObjectName("Hint")
        self.split_status.setWordWrap(True)
        rl.addWidget(self.split_status)
        self.split_pb = QProgressBar()
        self.split_pb.setVisible(False)
        rl.addWidget(self.split_pb)
        self.btn_split = QPushButton("开始拆分")
        self.btn_split.setObjectName("Primary")
        rl.addWidget(self.btn_split)
        self._right = right
        root.addWidget(right, 1)

        # 信号
        self.btn_merge.clicked.connect(self.run_merge)
        self.btn_merge_cancel.clicked.connect(self.cancel_merge)
        self.btn_split.clicked.connect(self.run_split)
        self.btn_browse.clicked.connect(self.pick_out)
        self.mode.currentIndexChanged.connect(self._sync_mode)
        make_droppable(self, lambda paths: None)  # 整页空白处不吞
        if which == "merge":
            right.hide()
        elif which == "split":
            left.hide()
        self._sync_mode()

    def _sync_mode(self):
        m = self.mode.currentData()
        for w in (self.lbl_every, self.spin_every, self.lbl_pages):
            w.setVisible(m == "every")
        for w in (self.lbl_range, self.ed_pages):
            w.setVisible(m == "range")

    def pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "选择保存位置")
        if d:
            self.out_edit.setText(d)

    def run_merge(self):
        if self.worker and self.worker.isRunning():
            return
        files = [str(p) for p in self.merge_panel.files]
        if len(files) < 2:
            feedback.notify(self, "至少放两份文件进来再合并。")
            return
        name = self.merge_name.text().strip() or "合并结果"
        out = str(Path(sysenv.export_dir()) / (name if name.lower().endswith(".pdf") else name + ".pdf"))
        if Path(out).exists() and not confirm(self, "覆盖已有文件", f"「{Path(out).name}」已经存在，继续会覆盖。确定继续吗？"):
            return
        self.merge_pb.setVisible(True)
        self.merge_pb.setRange(0, 0)
        self.btn_merge.setEnabled(False)
        self.btn_merge_cancel.setVisible(True)
        self.btn_merge_cancel.setEnabled(True)
        self.merge_status.setText("正在合并…")
        self.worker = MergeWorker(files, out, self.chk_book.isChecked(), self)
        self.worker.progress.connect(lambda m: (self.merge_status.setText(m),
                                                feedback.busy(self, "正在合并：" + m)))
        self.worker.done.connect(self._merge_done)
        self.worker.failed.connect(self._merge_fail)
        self.worker.start()

    def cancel_merge(self):
        if self.worker and self.worker.isRunning() and hasattr(self.worker, "cancel"):
            self.worker.cancel()
            self.btn_merge_cancel.setEnabled(False)
            self.merge_status.setText("正在取消…")

    def _merge_done(self, path):
        self.merge_pb.setVisible(False)
        self.btn_merge.setEnabled(True)
        self.btn_merge_cancel.setVisible(False)
        self.merge_status.setText(f"已生成：{path}")
        feedback.notify(self, f"合并好了：{path}", folder=str(Path(path).parent), ms=8000)

    def _merge_fail(self, msg):
        self.merge_pb.setVisible(False)
        self.btn_merge.setEnabled(True)
        self.btn_merge_cancel.setVisible(False)
        self.merge_status.setText("失败：" + friendly(msg, "合并 PDF"))
        QMessageBox.warning(self, "合并失败", friendly(msg, "合并 PDF"))

    def run_split(self):
        if self.worker and self.worker.isRunning():
            return
        files = self.split_panel.files
        if not files:
            feedback.notify(self, "先拖一个 PDF 进来，再点「开始拆分」。")
            return
        out = self.out_edit.text().strip()
        if not out:
            feedback.notify(self, "先选一下保存位置。")
            return
        Path(out).mkdir(parents=True, exist_ok=True)
        self.btn_split.setEnabled(False)
        self.split_pb.setVisible(True)
        self.split_pb.setRange(0, 0)
        self.split_status.setText("正在拆分…")
        feedback.busy(self, "正在拆分…")
        self.worker = SplitWorker(str(files[0]), out, self.mode.currentData(),
                                  self.spin_every.value(), self.ed_pages.text().strip(), self)
        self.worker.done.connect(self._split_done)
        self.worker.failed.connect(self._split_fail)
        self.worker.start()

    def _split_done(self, msg):
        self.btn_split.setEnabled(True)
        self.split_pb.setVisible(False)
        self.split_status.setText(msg + "，已放到 " + self.out_edit.text())
        feedback.notify(self, msg + "，已放到：" + self.out_edit.text(),
                        folder=self.out_edit.text(), ms=8000)

    def _split_fail(self, msg):
        self.btn_split.setEnabled(True)
        self.split_pb.setVisible(False)
        self.split_status.setText("失败：" + friendly(msg, "拆分 PDF"))
        QMessageBox.warning(self, "拆分失败", friendly(msg, "拆分 PDF"))
