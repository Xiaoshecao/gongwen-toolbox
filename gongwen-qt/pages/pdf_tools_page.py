# -*- coding: utf-8 -*-
"""PDF 工具箱（Qt 版）：加密 / 去密码 / 瘦身 / 按页提取 / Word 带书签导 PDF。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from gwtyper.core import office, sysenv
from gwtyper.core import pdf_engine as pe
from ui import feedback
from ui.filepanel import FilePanel, accept_suffix, card, hint
from pages.workers import BatchWorker
from pages.tools_pages import _page_head
from ui.strings import friendly

OPS = [
    ("encrypt", "加密（设个密码）"),
    ("decrypt", "去掉密码"),
    ("compress", "瘦身（压缩体积）"),
    ("extract", "按页提取"),
    ("bookmark", "Word 导 PDF（带书签）"),
    ("number", "加页码（可自定义格式）"),
]

# 待 core/naming.py：各操作的输出后缀集中在这里
_PDF_SUFFIX = {"encrypt": "-加密", "decrypt": "-去密码", "compress": "-瘦身",
               "extract": "-抽页", "bookmark": "", "number": "-加页码"}


def _pdf_out_name(stem: str, op: str) -> str:
    return f"{stem}{_PDF_SUFFIX[op]}.pdf"


class PdfToolsPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)
        root.addLayout(_page_head("PDF 工具箱", "加密、去密码、瘦身、抽页；Word 导 PDF 可带标题书签"))

        body = QHBoxLayout()
        body.setSpacing(10)
        left, ll = card()
        self.panel = FilePanel("要处理的文件", accept=accept_suffix({".pdf", ".docx", ".doc"}))
        ll.addWidget(self.panel)
        body.addWidget(left, 2)

        right, rl = card("做什么")
        self.op = QComboBox()
        for k, label in OPS:
            self.op.addItem(label, k)
        rl.addWidget(self.op)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.lbl_pwd = QLabel("密码")
        self.lbl_pages = QLabel("页码")
        self.lbl_fmt = QLabel("页码格式")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("密码")
        self.pages = QLineEdit()
        self.pages.setPlaceholderText("例如 1-3,5（不填就是全部）")
        self.fmt = QLineEdit("— {n} —")
        self.fmt.setPlaceholderText("页码格式，如 — {n} — 或 第 {n} 页 / 共 {total} 页")
        grid.addWidget(self.lbl_pwd, 0, 0)
        grid.addWidget(self.password, 0, 1)
        grid.addWidget(self.lbl_pages, 1, 0)
        grid.addWidget(self.pages, 1, 1)
        grid.addWidget(self.lbl_fmt, 2, 0)
        grid.addWidget(self.fmt, 2, 1)
        rl.addLayout(grid)

        # 每项说明只在选中该项时出现，避免一屏全是看不懂的字段（UX 报告 P1-2）
        self.lbl_what = hint("")
        rl.addWidget(self.lbl_what)

        row = QHBoxLayout()
        row.addWidget(QLabel("保存到"))
        self.out = QLineEdit(str(Path(sysenv.export_dir()) / "PDF 处理结果"))
        row.addWidget(self.out, 1)
        btn = QPushButton("浏览…")
        row.addWidget(btn)
        rl.addLayout(row)

        def browse():
            d = QFileDialog.getExistingDirectory(None, "选择保存位置")
            if d:
                self.out.setText(d)
        btn.clicked.connect(browse)

        self.pb = QProgressBar()
        self.pb.setVisible(False)
        rl.addWidget(self.pb)
        self.status = hint("先添加文件")
        rl.addWidget(self.status)
        self.btn_go = QPushButton("开始处理")
        self.btn_go.setObjectName("Primary")
        rl.addWidget(self.btn_go)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.clicked.connect(self.cancel)
        rl.addWidget(self.btn_cancel)
        rl.addWidget(hint("注：Word 导 PDF 带书签要用本机 WPS / Office；其他操作不依赖办公软件。"))
        rl.addStretch(1)
        body.addWidget(right, 3)
        root.addLayout(body, 1)

        self.op.currentIndexChanged.connect(self._sync)
        self.btn_go.clicked.connect(self.run)
        self.worker = None
        self._sync()

    def _sync(self):
        k = self.op.currentData()
        show_pwd = k in ("encrypt", "decrypt")
        show_pages = k == "extract"
        show_fmt = k == "number"
        for w in (self.lbl_pwd, self.password):
            w.setVisible(show_pwd)
        for w in (self.lbl_pages, self.pages):
            w.setVisible(show_pages)
        for w in (self.lbl_fmt, self.fmt):
            w.setVisible(show_fmt)
        tips = {
            "encrypt": "给 PDF 设一个打开密码，别人要有密码才能看。",
            "decrypt": "去掉已有密码，得先知道原密码。",
            "compress": "尽量压小文件，画质基本不变。",
            "extract": "从每份 PDF 里抽出指定页，写成新 PDF；不填就是全部。",
            "bookmark": "把 Word 转成 PDF，并按标题生成书签目录（用本机 WPS/Office）。",
            "number": "给每页加页码，{n} 是页码，{total} 是总页数。",
        }
        self.lbl_what.setText(tips.get(k, ""))

    def run(self):
        if self.worker and self.worker.isRunning():
            return
        if not self.panel.files:
            feedback.notify(self, "先在左边添加要处理的 PDF 文件。")
            return
        k = self.op.currentData()
        out = Path(self.out.text().strip())
        out.mkdir(parents=True, exist_ok=True)
        pwd = self.password.text()
        spec = self.pages.text().strip()
        if k in ("encrypt", "decrypt") and not pwd:
            self.password.setFocus()
            feedback.notify(self, "这一项要填密码：加密设一个新密码，去密码填原密码。")
            return

        def one(src):
            src = Path(src)
            dst = str(out / _pdf_out_name(src.stem, k))
            if k == "encrypt":
                pe.encrypt(str(src), dst, pwd)
            elif k == "decrypt":
                pe.decrypt(str(src), dst, pwd)
            elif k == "compress":
                pe.compress(str(src), dst)
            elif k == "extract":
                total = pe.pdf_page_count(str(src))
                pe.extract_pages(str(src), dst, spec or f"1-{total}")
            elif k == "bookmark":
                office.word_to_pdf_bookmarked(str(src), dst)
            elif k == "number":
                pe.stamp_page_numbers(str(src), dst, self.fmt.text().strip() or "{n}")

        self.pb.setVisible(True)
        self.pb.setRange(0, len(self.panel.files))
        self.btn_go.setEnabled(False)
        self.btn_cancel.setVisible(True)
        self.btn_cancel.setEnabled(True)
        self.worker = BatchWorker([str(p) for p in self.panel.files], one, self)
        self.worker.progress.connect(lambda i, n, name: (self.pb.setValue(i - 1),
                                                         self.status.setText(f"[{i}/{n}] {name}"),
                                                         feedback.busy(self, f"正在处理 [{i}/{n}] {name}", i, n)))
        self.worker.done.connect(self._done)
        self.worker.failed.connect(lambda m: QMessageBox.warning(self, "处理失败", friendly(m, "处理 PDF")))
        self.worker.start()

    def cancel(self):
        if self.worker and self.worker.isRunning() and hasattr(self.worker, "cancel"):
            self.worker.cancel()
            self.btn_cancel.setEnabled(False)
            self.status.setText("正在取消，做完当前这份就停…")

    def _done(self, ok, bad):
        self.pb.setValue(self.pb.maximum())
        self.btn_go.setEnabled(True)
        self.btn_cancel.setVisible(False)
        self.status.setText(f"处理 {ok} 份" + (f"，失败 {len(bad)} 份" if bad else ""))
        if bad:
            QMessageBox.warning(self, "部分失败", "\n".join(bad[:8]) + "\n\n已成功的文件不受影响，可重试失败的。")
        feedback.notify(self, f"好了 {ok} 份，在：{self.out.text()}", folder=self.out.text(), ms=8000)
