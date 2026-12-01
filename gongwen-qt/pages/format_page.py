# -*- coding: utf-8 -*-
"""公文排版页（Qt 版）：添加文件 → 只读体检 → 结果表。

性能设计：
- 检查放在后台线程（QThread），界面不卡；
- 解析结果按「路径 + 修改时间」缓存，重复检查同一份文件不再重新解析；
- 同一次检查里多份文件并行解析（线程池），只用 CPU 解析，结果仍按顺序回填。
"""
from __future__ import annotations

import copy
import logging
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QThread, Qt, Signal
from PySide6.QtGui import QDesktopServices, QFont, QKeySequence, QShortcut
from PySide6.QtCore import QUrl
from ui import feedback
from ui.filepanel import make_droppable
from ui.strings import friendly
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFrame, QMenu,
                               QHBoxLayout, QHeaderView, QLineEdit, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox,
                               QProgressBar, QPushButton, QRadioButton,
                               QSplitter, QStackedWidget, QTableView,
                               QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from gwtyper.core import sysenv

from gwtyper.core import apply as applymod
from gwtyper.core import check as checkmod
from gwtyper.core import classify as clsmod
from gwtyper.core import parse_docx
from gwtyper.core import rules as rulesmod
from gwtyper.core.model import ROLE_CN

COLS = ["等级", "位置", "类型", "检查项", "现在", "应为"]
LEVEL_CN = {"error": "必改", "warn": "建议", "info": "提示"}
PROFILES = [("gb9704", "国家标准 GB/T 9704 公文格式"),
            ("news", "新闻稿 / 通讯"),
            ("report", "述职 / 总结报告")]

# 手工指定角色时下拉里出现的顺序
ROLE_ORDER = ["title", "subtitle", "h1", "h2", "h3", "body", "lead",
              "table_caption", "note", "attach", "signature", "date",
              "blank", "other"]

# —— 本页文案（集中在这里，以后抽 ui/strings.py 时整段搬走）——
T_ADD = "① 添加公文…（也可以把文件拖进来）"
T_ADD_SHORT = "① 添加公文…"
T_START = "② 开始排版…"
T_CHECK = "检查问题（不改文件）"
T_ROLES = "改段落类型…"
T_EXPORT = "导出检查结果…"
T_MORE = "更多 ▾"
T_PIPELINE = "一键全流程…"
T_PROFILE = "排版规范"
T_RULES = "改这套规范…"
T_LEARN = "照这份公文学规范…"
T_EMPTY_LIST = "把 Word / PDF 拖到这里，或点「添加公文…」"

CACHE_MAX = 64          # 最多缓存 64 份解析结果，超过丢最旧
_CACHE_LOCK = threading.Lock()


def _final_name(stem: str) -> str:
    """排版结果的文件名。待 core/naming.py 就绪后切换为 naming.final_docx。"""
    try:
        from gwtyper.core.naming import final_docx
    except Exception:  # noqa: BLE001
        return f"{stem}-排版后.docx"
    try:
        return final_docx(stem)
    except Exception:  # noqa: BLE001
        return f"{stem}-排版后.docx"

# 解析缓存：{路径: (mtime, size, Doc)}，按最近使用排序
_CACHE: "OrderedDict[str, tuple[float, int, object]]" = OrderedDict()


class RoleDialog(QDialog):
    """检查之后，人工把某一段的类型改掉（旧版「段落类型」窗口的 Qt 版）。

    只记录「和自动识别不一样」的段落，存成 {段号: 类型}，交给 apply/check。
    """

    def __init__(self, path, doc, current: dict[int, str] | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"调整段落类型 — {Path(path).name}")
        self.resize(820, 640)
        self.doc = doc
        self.current = dict(current or {})

        root = QVBoxLayout(self)
        tip = QLabel("自动识别偶尔会认错段落的类型（比如把引导语当成二级标题）。"
                     "在这里改过来，检查结果和排版都会按你改的来。")
        tip.setWordWrap(True)
        tip.setObjectName("Hint")
        root.addWidget(tip)

        self.table = QTableWidget(len(doc.paras), 4)
        self.table.setHorizontalHeaderLabels(["#", "内容", "自动识别的类型", "我指定的类型"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Fixed)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 46)
        self.table.setColumnWidth(2, 112)
        self.table.setColumnWidth(3, 150)

        for i, p in enumerate(doc.paras):
            self.table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            txt = (p.text or "").strip().replace("\n", " ")
            if len(txt) > 60:
                txt = txt[:60] + "…"
            self.table.setItem(i, 1, QTableWidgetItem(txt or "（空段）"))
            self.table.setItem(i, 2, QTableWidgetItem(ROLE_CN.get(p.role, p.role)))
            cb = QComboBox()
            cb.addItem("（用自动识别）", None)
            for r in ROLE_ORDER:
                cb.addItem(ROLE_CN.get(r, r), r)
            want = self.current.get(i)
            if want:
                j = cb.findData(want)
                if j >= 0:
                    cb.setCurrentIndex(j)
            self.table.setCellWidget(i, 3, cb)

        root.addWidget(self.table, 1)

        btns = QHBoxLayout()
        self.btn_reset = QPushButton("全部恢复自动识别")
        self.btn_reset.clicked.connect(self._reset_all)
        btns.addWidget(self.btn_reset)
        btns.addStretch(1)
        self.bb = QDialogButtonBox(QDialogButtonBox.Cancel)
        self.btn_save = QPushButton("保存")
        self.btn_save.setObjectName("Primary")
        self.bb.addButton(self.btn_save, QDialogButtonBox.AcceptRole)
        self.btn_save.clicked.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        btns.addWidget(self.bb)
        root.addLayout(btns)

    def _reset_all(self):
        for i in range(self.table.rowCount()):
            cb = self.table.cellWidget(i, 3)
            if cb:
                cb.setCurrentIndex(0)

    def result_overrides(self) -> dict[int, str]:
        out: dict[int, str] = {}
        for i in range(self.table.rowCount()):
            cb = self.table.cellWidget(i, 3)
            if not cb:
                continue
            r = cb.currentData()
            if r:
                out[i] = r
        return out


def _load_doc(path: str):
    """读解析结果：按「路径 + 修改时间 + 大小」命中缓存，LRU 上限 CACHE_MAX。"""
    st = os.stat(path)
    with _CACHE_LOCK:
        hit = _CACHE.get(path)
        if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
            _CACHE.move_to_end(path)
            return hit[2], True
    doc = parse_docx.parse(path)
    with _CACHE_LOCK:
        _CACHE[path] = (st.st_mtime, st.st_size, doc)
        while len(_CACHE) > CACHE_MAX:
            _CACHE.popitem(last=False)
    return doc, False


def _classified(doc, overrides: dict[int, str] | None = None):
    """返回「排好类型」的副本：classify 会就地写 p.role，不能动缓存里的对象。"""
    paras = [copy.copy(p) for p in doc.paras]
    auto, review = clsmod.classify(paras, overrides=overrides)
    d = copy.copy(doc)
    d.paras = paras
    return d, auto, review


def _check_one(path: str, profile: str, overrides: dict[int, str] | None = None):
    """返回 (findings, parsed_from_cache)。"""
    doc, cached = _load_doc(path)
    d, _auto, _review = _classified(doc, overrides)
    fs = checkmod.check(d, rulesmod.load(profile))
    return fs, cached


class FindingsModel(QAbstractTableModel):
    def __init__(self, rows=None):
        super().__init__()
        self.rows = rows or []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=None):
        return len(self.rows)

    def columnCount(self, parent=None):
        return len(COLS)

    def headerData(self, s, orient, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orient == Qt.Horizontal:
            return COLS[s]
        return None

    def data(self, idx, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        f = self.rows[idx.row()]
        loc = f"第{f.index + 1}段" if f.index is not None else "整篇"
        vals = [LEVEL_CN.get(f.level, f.level), loc, ROLE_CN.get(f.role, f.role),
                f.field, f.actual, f.expected]
        return vals[idx.column()]


class CheckWorker(QThread):
    done = Signal(object, int, int, float, int, object)   # rows, err, warn, ms, cached, groups
    failed = Signal(object)
    progress = Signal(int, int, str)

    def __init__(self, files: list[str], profile: str, parent=None, overrides=None):
        super().__init__(parent)
        self.files = files
        self.profile = profile
        self.overrides = overrides or {}
        self._cancel = False
        self.was_cancelled = False

    def request_cancel(self):
        self._cancel = True

    def run(self):
        t0 = time.perf_counter()
        rows, errors, cached_n = [], [], 0
        n = len(self.files)
        seen, lock = 0, threading.Lock()

        def one(path):
            nonlocal seen
            if self._cancel:              # 每份开始前看一眼取消标志
                return None
            with lock:
                seen += 1
                k = seen
            self.progress.emit(k, n, Path(path).name)
            return _check_one(path, self.profile, self.overrides.get(path))

        try:
            # 多份并行解析（最多 4 个线程），结果按文件顺序汇总
            with ThreadPoolExecutor(max_workers=min(4, max(1, n))) as ex:
                results = [r for r in ex.map(one, self.files) if r is not None]
            self.was_cancelled = len(results) < n
            groups = list(zip(self.files, [fs for fs, _c in results]))
            for fs, cached in results:
                rows.extend(fs)
                if cached:
                    cached_n += 1
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"{exc}")
            return
        err = sum(1 for f in rows if f.level == "error")
        warn = sum(1 for f in rows if f.level == "warn")
        self.done.emit(rows, err, warn, (time.perf_counter() - t0) * 1000, cached_n, groups)


class ApplyWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(int, list, str)          # ok, failed[(名字, 原因)], 输出目录
    failed = Signal(str)

    def __init__(self, files, profile, out_dir, same_dir, export_pdf, parent=None, overrides=None):
        super().__init__(parent)
        self.files, self.profile = list(files), profile
        self.out_dir, self.same_dir, self.export_pdf = out_dir, same_dir, export_pdf
        self.overrides = overrides or {}
        self._cancel = False
        self.was_cancelled = False

    def request_cancel(self):
        self._cancel = True

    def run(self):
        try:
            rules = rulesmod.load(self.profile)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"排版规范读不出来：{exc}")
            return
        ok = 0
        bad: list = []
        n = len(self.files)
        for i, src in enumerate(self.files, 1):
            if self._cancel:              # 每份开始前看一眼取消标志
                self.was_cancelled = True
                break
            src = Path(src)
            self.progress.emit(i, n, src.name)
            try:
                folder = src.parent if self.same_dir else Path(self.out_dir)
                folder.mkdir(parents=True, exist_ok=True)
                out = folder / _final_name(src.stem)
                applymod.apply(str(src), rules, str(out), 0.45,
                               overrides=self.overrides.get(str(src)))
                if self.export_pdf:
                    try:
                        from gwtyper.core import pdfwrite
                        pdfwrite.docx_to_pdf(str(out), str(out.with_suffix(".pdf")))
                    except Exception as pexc:  # noqa: BLE001
                        bad.append((out.stem + ".pdf", f"导 PDF 失败：{pexc}"))
                ok += 1
            except Exception as exc:  # noqa: BLE001
                bad.append((src.name, str(exc)))
        self.done.emit(ok, bad, str(self.out_dir if not self.same_dir else "和原文件放一起"))


class PipelineWorker(QThread):
    """一键全流程：检查 → 按排版规范排版 → 可选导 PDF → 汇总报告(Word)。"""

    progress = Signal(int, int, str)
    done = Signal(int, int, str)          # 完成份数, 失败份数, 输出目录
    failed = Signal(str)

    def __init__(self, files, profile, out_dir, export_pdf, parent=None, overrides=None):
        super().__init__(parent)
        self.files = list(files)
        self.profile = profile
        self.out_dir = out_dir
        self.export_pdf = export_pdf
        self.overrides = overrides or {}
        self._cancel = False
        self.was_cancelled = False

    def request_cancel(self):
        self._cancel = True

    def run(self):
        try:
            rules = rulesmod.load(self.profile)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"排版规范读不出来：{exc}")
            return
        out_dir = Path(self.out_dir)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"输出目录建不出来：{exc}")
            return
        entries, ok, bad = [], 0, []
        n = len(self.files)
        for i, src in enumerate(self.files, 1):
            if self._cancel:              # 每份开始前看一眼取消标志
                self.was_cancelled = True
                break
            src = Path(src)
            self.progress.emit(i, n, src.name)
            try:
                doc, _cached = _load_doc(str(src))
                d, _auto, review = _classified(doc, self.overrides.get(str(src)))
                fs = checkmod.check(d, rules)
                entries.append((d, fs, review))
                out = out_dir / _final_name(src.stem)
                applymod.apply(str(src), rules, str(out), 0.45,
                               overrides=self.overrides.get(str(src)))
                if self.export_pdf:
                    from gwtyper.core import pdfwrite
                    pdfwrite.docx_to_pdf(str(out), str(out.with_suffix(".pdf")))
                ok += 1
            except Exception as exc:  # noqa: BLE001
                bad.append(src.name)
                logging.getLogger(__name__).warning("一键全流程失败 %s: %s", src, exc)
        if entries:
            try:
                from gwtyper.core import report as repmod
                repmod.build_batch_docx(out_dir / "体检汇总.docx", entries, self.profile)
            except Exception as exc:  # noqa: BLE001
                logging.getLogger(__name__).warning("汇总报告失败：%s", exc)
        self.done.emit(ok, len(bad), str(out_dir))


class ApplyDialog(QDialog):
    """开始排版：选输出位置、是否顺带导出 PDF。"""

    def __init__(self, files, profile_label, parent=None):
        super().__init__(parent)
        self.setWindowTitle("开始排版")
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)

        t = QLabel(f"把 {len(files)} 份公文按「{profile_label}」重排一遍")
        t.setObjectName("H2")
        lay.addWidget(t)
        tip = QLabel(f"只写新文件，原文件不动。输出文件名统一为「{_final_name('原名')}」。")
        tip.setObjectName("Hint")
        tip.setWordWrap(True)
        lay.addWidget(tip)

        self.rb_same = QRadioButton("和原文件放在一起")
        self.rb_same.setChecked(True)
        lay.addWidget(self.rb_same)
        row = QHBoxLayout()
        self.rb_dir = QRadioButton("放到指定文件夹")
        row.addWidget(self.rb_dir)
        self.ed_dir = QLineEdit(str(Path(sysenv.export_dir()) / "排版结果"))
        self.ed_dir.setEnabled(False)
        row.addWidget(self.ed_dir, 1)
        self.btn_browse = QPushButton("浏览…")
        self.btn_browse.setEnabled(False)
        row.addWidget(self.btn_browse)
        lay.addLayout(row)

        self.chk_pdf = QCheckBox("同时导出一份 PDF")
        self.chk_pdf.setChecked(True)
        lay.addWidget(self.chk_pdf)

        lst = QListWidget()
        for f in files:
            lst.addItem(f"{Path(f).name}　→　{_final_name(Path(f).stem)}")
        lst.setSelectionMode(QListWidget.NoSelection)
        lay.addWidget(lst, 1)

        btns = QDialogButtonBox()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        okbtn = QPushButton("开始排版")
        okbtn.setObjectName("Primary")
        okbtn.clicked.connect(self.accept)
        btns.addButton(cancel, QDialogButtonBox.RejectRole)
        btns.addButton(okbtn, QDialogButtonBox.AcceptRole)
        lay.addWidget(btns)

        self.rb_dir.toggled.connect(self._sync)
        self.btn_browse.clicked.connect(self._browse)

    def _sync(self):
        on = self.rb_dir.isChecked()
        self.ed_dir.setEnabled(on)
        self.btn_browse.setEnabled(on)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "选择输出文件夹")
        if d:
            self.ed_dir.setText(d)

    def settings(self):
        return {
            "same_dir": self.rb_same.isChecked(),
            "out_dir": self.ed_dir.text().strip(),
            "export_pdf": self.chk_pdf.isChecked(),
        }


from ui.preview import PdfPreview


class PipelineDialog(QDialog):
    """一键全流程前的设置：输出目录、是否同时导 PDF。"""

    def __init__(self, count: int, profile_label: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("一键全流程")
        self.setMinimumWidth(520)
        v = QVBoxLayout(self)
        v.setSpacing(10)
        t = QLabel(f"把左边 {count} 份文件走一遍：检查 → 按排版规范排版 → 导 PDF → 汇总报告")
        t.setWordWrap(True)
        v.addWidget(t)
        v.addWidget(QLabel(f"{T_PROFILE}：{profile_label}"))
        row = QHBoxLayout()
        row.addWidget(QLabel("结果放到"))
        self.ed = QLineEdit(str(Path(sysenv.export_dir()) / "公文处理结果"))
        row.addWidget(self.ed, 1)
        b = QPushButton("浏览…")
        b.clicked.connect(self._browse)
        row.addWidget(b)
        v.addLayout(row)
        self.chk_pdf = QCheckBox("同时导出一份 PDF")
        self.chk_pdf.setChecked(True)
        v.addWidget(self.chk_pdf)
        hint = QLabel(f"原文件不会被改动；每份结果都是「{_final_name('原名')}」。")
        hint.setObjectName("Hint")
        v.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("开始")
        bb.button(QDialogButtonBox.Cancel).setText("取消")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "选结果放到哪儿", self.ed.text())
        if d:
            self.ed.setText(d)

    def settings(self) -> dict:
        return {"out_dir": self.ed.text().strip(), "export_pdf": self.chk_pdf.isChecked()}


class FormatPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.files: list[Path] = []
        self.worker: CheckWorker | None = None
        self.apply_worker: ApplyWorker | None = None
        self.pipe_worker: PipelineWorker | None = None
        self._busy = ""                    # 空 / check / apply / pipe
        self._pipe_pdf = False
        self.groups: list = []             # [(文件, findings)]，导出用
        # 人工指定过的段落类型：{文件路径: {段号: 类型}}
        self.overrides: dict[str, dict[int, str]] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        bar = QHBoxLayout()
        title = QLabel("公文排版")
        title.setObjectName("H1")
        bar.addWidget(title)
        bar.addSpacing(14)
        self.lbl_profile = QLabel(T_PROFILE)
        bar.addWidget(self.lbl_profile)
        self.combo = QComboBox()
        self._fill_profiles()
        try:                       # 恢复上次用的排版规范
            _want = (sysenv.load_prefs() or {}).get("qt_profile")
            _i = self.combo.findData(_want)
            if _i >= 0:
                self.combo.setCurrentIndex(_i)
        except Exception:  # noqa: BLE001
            pass
        self.combo.currentIndexChanged.connect(self._remember_profile)
        bar.addWidget(self.combo)
        # 这两个低频动作用菜单收纳，免得工具栏太长把窗口撑宽
        self.btn_rules = QPushButton(T_RULES)
        self.btn_rules.setToolTip("调页边距、页码、各段落的字体字号行距（可另存为自己的规范）")
        self.btn_learn_rules = QPushButton(T_LEARN)
        self.btn_learn_rules.setToolTip("给一份已经排好的公文，我学出它的页边距、字号、行距，存成一套新规范")
        bar.addStretch(1)

        # 动作按钮：列表空着只露「① 添加公文…」；加了文件「② 开始排版…」当主按钮，其余降为辅
        self.btn_add = QPushButton(T_ADD)
        self.btn_add.setToolTip("选中 Word / PDF 添加进来，也可以直接把文件拖到左边列表")
        self._font_add = QFont(self.btn_add.font())
        self._font_big = QFont(self._font_add)
        if self._font_big.pointSizeF() > 0:
            self._font_big.setPointSizeF(self._font_big.pointSizeF() + 3.5)
        self._font_big.setBold(True)
        self.btn_check = QPushButton(T_CHECK)
        self.btn_check.setToolTip("只读检查，不改原文；结果列在右边")
        self.btn_roles = QPushButton(T_ROLES)
        self.btn_roles.setToolTip("检查之后，如果某一段的类型认错了，在这里改过来；检查和排版都会按你改的来")
        self.btn_csv = QPushButton(T_EXPORT)
        self.btn_csv.setToolTip("把检查结果存成 Excel 或 CSV")
        self.btn_more = QPushButton(T_MORE)
        self.btn_more.setToolTip("更多：连检查带排版一次做完")
        self.btn_apply = QPushButton(T_START)
        self.btn_apply.setToolTip("按选定的排版规范重排，另存新文件，原文不动")
        for b in (self.btn_add, self.btn_check, self.btn_roles, self.btn_csv,
                  self.btn_more, self.btn_apply):
            bar.addWidget(b)
        self.btn_csv.clicked.connect(self.export_findings)

        self.menu_more = QMenu(self)
        self.act_pipeline = self.menu_more.addAction(T_PIPELINE)
        self.act_pipeline.setToolTip("检查 → 排版 → 导 PDF → 生成体检汇总报告，一次做完")
        self.act_pipeline.triggered.connect(self.run_pipeline)
        self.act_rules = self.menu_more.addAction(T_RULES)
        self.act_rules.setToolTip("调页边距、页码、各段落的字体字号行距（可另存为自己的规范）")
        self.act_rules.triggered.connect(self.open_rules_editor)
        self.act_learn = self.menu_more.addAction(T_LEARN)
        self.act_learn.setToolTip("给一份已经排好的公文，我学出它的页边距、字号、行距，存成一套新规范")
        self.act_learn.triggered.connect(self.learn_from_file)
        root.addLayout(bar)

        # 长任务：进度条 + 取消（平时藏起来，不占地方）
        prog = QHBoxLayout()
        prog.setSpacing(8)
        self.pb = QProgressBar()
        self.pb.setVisible(False)
        self.pb.setMinimum(0)
        self.pb.setMaximum(1)
        self.pb.setValue(0)
        prog.addWidget(self.pb, 1)
        self.btn_cancel = QPushButton("取消")
        self.btn_cancel.setVisible(False)
        self.btn_cancel.setToolTip("做完手上这一份就停")
        self.btn_cancel.clicked.connect(self.cancel_work)
        prog.addWidget(self.btn_cancel)
        root.addLayout(prog)


        split = QSplitter(Qt.Horizontal)
        left = QFrame()
        left.setObjectName("Card")
        lv = QVBoxLayout(left)
        lv.setContentsMargins(12, 12, 12, 12)
        lv.setSpacing(6)
        lv.addWidget(self._h2("文件"))
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._file_menu)
        make_droppable(self.list, lambda paths: [self._add(Path(p)) for p in paths])
        # Delete 键删选中的（只在本列表里生效，不影响别的页面）
        self._sc_del = QShortcut(QKeySequence.Delete, self.list)
        self._sc_del.setContext(Qt.WidgetShortcut)
        self._sc_del.activated.connect(self._remove_selected)

        # 空列表时给一句居中引导，比空白的白框好看
        self.page_empty = QWidget()
        ev = QVBoxLayout(self.page_empty)
        ev.setContentsMargins(18, 18, 18, 18)
        self.lbl_empty = QLabel(T_EMPTY_LIST)
        self.lbl_empty.setObjectName("Hint")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        ev.addWidget(self.lbl_empty, 1)
        make_droppable(self.page_empty, lambda paths: [self._add(Path(p)) for p in paths])

        self.stack = QStackedWidget()
        self.stack.addWidget(self.page_empty)   # 0：空状态
        self.stack.addWidget(self.list)         # 1：有文件
        lv.addWidget(self.stack, 1)
        self.lbl_sum = QLabel("还没有文件")
        self.lbl_sum.setObjectName("Hint")
        lv.addWidget(self.lbl_sum)

        right = QFrame()
        right.setObjectName("Card")
        rv = QVBoxLayout(right)
        rv.setContentsMargins(12, 12, 12, 12)
        rv.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(self._h2("检查结果"))
        head.addStretch(1)
        self.lbl_time = QLabel("")
        self.lbl_time.setObjectName("Hint")
        head.addWidget(self.lbl_time)
        rv.addLayout(head)
        self.table = QTableView()
        self.model = FindingsModel()
        self.table.setModel(self.model)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        # 六列挤在三栏中间容易横向溢出：给前五列定宽，最后一列（应为）自适应拉伸
        for _i, _w in enumerate((46, 64, 64, 108, 118)):
            self.table.setColumnWidth(_i, _w)
        rv.addWidget(self.table, 1)

        prev = QFrame()
        prev.setObjectName("Card")
        pv = QVBoxLayout(prev)
        pv.setContentsMargins(12, 12, 12, 12)
        pv.setSpacing(6)
        ph = QHBoxLayout()
        ph.addWidget(self._h2("版面预览"))
        ph.addStretch(1)
        self.prev_mode = QComboBox()
        self.prev_mode.addItem("原件", "src")
        self.prev_mode.addItem("排版后", "out")
        ph.addWidget(self.prev_mode)
        pv.addLayout(ph)
        self.preview = PdfPreview()
        pv.addWidget(self.preview, 1)

        split.addWidget(left)
        split.addWidget(right)
        split.addWidget(prev)
        split.setSizes([260, 560, 460])
        root.addWidget(split, 1)

        self.btn_add.clicked.connect(self.add_files)
        self.btn_check.clicked.connect(self.run_check)
        self.btn_roles.clicked.connect(self.edit_roles)
        self.btn_apply.clicked.connect(self.run_apply)
        self.btn_more.clicked.connect(self._open_more)
        self.btn_rules.clicked.connect(self.open_rules_editor)
        self.btn_learn_rules.clicked.connect(self.learn_from_file)
        self.combo.currentIndexChanged.connect(lambda _i: None)
        self.list.currentRowChanged.connect(lambda _i: self._preview_current())
        self.prev_mode.currentIndexChanged.connect(lambda _i: self._preview_current())
        self._last_out: Path | None = None
        self._update_actions()

    def _open_more(self):
        """「更多 ▾」：把一键全流程之类的低频动作收进来。"""
        self.menu_more.exec(self.btn_more.mapToGlobal(
            self.btn_more.rect().bottomLeft()))

    # ---- 按钮状态 ----
    def _set_primary(self, btn, on: bool):
        name = "Primary" if on else ""
        if btn.objectName() == name:
            return
        btn.setObjectName(name)
        btn.style().unpolish(btn)
        btn.style().polish(btn)

    def _update_actions(self):
        """空列表只露一个大号添加按钮；有文件后「开始排版」当主按钮。"""
        has = bool(self.files)
        busy = bool(self._busy)
        self.btn_add.setVisible(True)
        self.btn_add.setText(T_ADD_SHORT if has else T_ADD)
        self.btn_add.setFont(self._font_add if has else self._font_big)
        self.btn_add.setMinimumHeight(32 if has else 46)
        self._set_primary(self.btn_add, not has and not busy)
        for b in (self.btn_check, self.btn_roles, self.btn_csv, self.btn_more,
                  self.btn_apply):
            b.setVisible(has)
        self._set_primary(self.btn_apply, has and not busy)
        self.btn_check.setEnabled(has and not busy)
        self.btn_roles.setEnabled(has and not busy)
        self.btn_csv.setEnabled(has and not busy and bool(self.groups))
        self.btn_apply.setEnabled(has and not busy)
        self.btn_more.setEnabled(has and not busy)
        self.act_pipeline.setEnabled(has and not busy)
        self.btn_rules.setEnabled(not busy)
        self.btn_learn_rules.setEnabled(not busy)
        self.act_rules.setEnabled(not busy)
        self.act_learn.setEnabled(not busy)
        self.combo.setEnabled(not busy)
        # 空列表时连规范设置也收起来，工具栏只剩一个大按钮，新人不会分神
        for w in (self.lbl_profile, self.combo):
            w.setVisible(has)
        self.btn_add.setEnabled(not busy)
        self.pb.setVisible(busy)
        self.btn_cancel.setVisible(busy)
        # 左栏：空状态引导 / 文件列表
        self.stack.setCurrentIndex(1 if has else 0)


    def _preview_current(self):
        row = self.list.currentRow()
        if row < 0 or row >= len(self.files):
            self.preview.clear("点左边一个文件就能看版面")
            return
        if self.prev_mode.currentData() == "out":
            src = self.files[row]
            out = src.with_name(_final_name(src.stem))
            if out.exists():
                self.preview.show_file(out)
            else:
                self.preview.show_file(src)
                self.preview.lbl.setText("还没排版过，现在显示的是原件")
            return
        self.preview.show_file(self.files[row])

    def _h2(self, text):
        w = QLabel(text)
        w.setObjectName("H2")
        return w

    def learn_from_file(self):
        """照一份已排好的公文学出一套排版规范（页边距、字号、行距、缩进）。"""
        from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
        f, _ = QFileDialog.getOpenFileName(self, "选一份已经排好的公文", "", "Word 文档 (*.docx)")
        if not f:
            return
        try:
            from gwtyper.core import learn as learnmod
            prof = learnmod.learn(f)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "学不了", f"读这份文件时出错：{friendly(exc, '学习样式')}")
            return
        name, ok = QInputDialog.getText(self, "给这套排版规范起个名字", "名字：",
                                        text=str(prof.get("name") or "参照件规范"))
        if not ok:
            return
        prof["name"] = (name or "").strip() or prof.get("name")
        try:
            from gwtyper.core import rules as rulesmod
            target = rulesmod.save_target(prof["name"])
            learnmod.save(prof, target)
            rulesmod._load_path.cache_clear()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "存不了", friendly(exc, "保存样式"))
            return
        self._fill_profiles(keep=target.stem)
        feedback.notify(self,
                        f"已按这份文件生成排版规范「{prof['name']}」，并切换过去。"
                        "可以直接点「开始排版…」用这套规范排别的公文。", ms=9000)

    # ---- 排版规范 ----
    def _profiles(self):
        """按 rules 目录（内置 + 用户的）列出可选的排版规范。"""
        out = []
        try:
            for key in rulesmod.available():
                label = key
                try:
                    r = rulesmod.load(key)
                    label = str(r.get("name") or key)
                except Exception:  # noqa: BLE001
                    pass
                out.append([key, label])
        except Exception:  # noqa: BLE001
            out = [[k, v] for k, v in PROFILES]
        if not out:
            out = [[k, v] for k, v in PROFILES]
        # 两套规范同名时带上文件名区分，免得下拉里两条一模一样
        seen = {}
        for row in out:
            seen[row[1]] = seen.get(row[1], 0) + 1
        for row in out:
            if seen[row[1]] > 1:
                row[1] = f"{row[1]}（{row[0]}）"
        return [(k, v) for k, v in out]

    def _fill_profiles(self, keep=None):
        cur = keep or (self.combo.currentData() if self.combo.count() else None)
        self.combo.blockSignals(True)
        self.combo.clear()
        for key, label in self._profiles():
            self.combo.addItem(label, key)
        if cur:
            i = self.combo.findData(cur)
            if i >= 0:
                self.combo.setCurrentIndex(i)
        self.combo.blockSignals(False)

    def open_rules_editor(self):
        key = self.combo.currentData() or "gb9704"
        try:
            from ui.rules_editor import RulesDialog
        except Exception:  # noqa: BLE001
            try:
                from gongwen_qt.ui.rules_editor import RulesDialog  # type: ignore
            except Exception as exc:  # noqa: BLE001
                QMessageBox.warning(self, "打不开", f"改这套规范的窗口加载失败：{friendly(exc, '打开排版规范')}")
                return
        dlg = RulesDialog(self, key)
        if dlg.exec() and dlg.saved_key:
            self._fill_profiles(keep=dlg.saved_key)
            self._refresh() if hasattr(self, "_refresh") else None
            if self.files:
                self.run_check()
            self.lbl_time.setText("排版规范已更新")

    # ---- 行为 ----
    def add_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择公文", "", "公文 (*.docx *.doc *.wps *.rtf);;所有文件 (*)")
        for p in paths:
            self._add(Path(p))

    def _add(self, p: Path):
        if not p.exists() or p in self.files:
            return
        self.files.append(p)
        it = QListWidgetItem(p.name)
        it.setToolTip(str(p))
        self.list.addItem(it)
        self._after_files_changed()
        if self.list.currentRow() < 0:
            self.list.setCurrentRow(0)

    def _after_files_changed(self):
        """文件列表变了：刷新计数、按钮层级与空状态。"""
        n = len(self.files)
        self.lbl_sum.setText(f"{n} 份" if n else "还没有文件")
        if not n:
            self.preview.clear("点左边一个文件就能看版面")
            self.model.set_rows([])
            self.groups = []
            self.lbl_time.setText("")
        self._update_actions()

    def _sel_rows(self) -> list[int]:
        return sorted(self.list.row(i) for i in self.list.selectedItems())

    def _remove_selected(self):
        """把选中的文件从列表里拿掉（磁盘上的原件不动）。"""
        rows = self._sel_rows()
        if not rows:
            return
        if self._busy:
            feedback.notify(self, "正在排版，等这次做完再删。")
            return
        for r in reversed(rows):
            if 0 <= r < len(self.files):
                p = self.files.pop(r)
                self.overrides.pop(str(p), None)
                self.list.takeItem(r)
        self._after_files_changed()

    def _clear_files(self):
        if self._busy:
            feedback.notify(self, "正在排版，等这次做完再清空。")
            return
        if not self.files:
            return
        if len(self.files) > 1:
            if QMessageBox.question(
                    self, "清空列表",
                    f"把 {len(self.files)} 份文件都从列表里拿掉？（磁盘上的原件不动）",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No) != QMessageBox.Yes:
                return
        self.files.clear()
        self.list.clear()
        self.overrides.clear()
        self._after_files_changed()

    def _file_menu(self, pos):
        """列表右键：移除选中 / 清空。"""
        if not self.files:
            return
        m = QMenu(self)
        rows = self._sel_rows()
        a1 = m.addAction(f"移除选中的 {len(rows)} 份" if rows else "移除")
        a1.setEnabled(bool(rows))
        a1.triggered.connect(self._remove_selected)
        m.addSeparator()
        a2 = m.addAction("清空列表")
        a2.triggered.connect(self._clear_files)
        m.exec(self.list.mapToGlobal(pos))

    # ---- 长任务：进度条 / 取消 ----
    def _start_busy(self, kind: str, text: str):
        self._busy = kind
        self.pb.setMaximum(1)
        self.pb.setValue(0)
        self.pb.setFormat(text)
        self.btn_cancel.setEnabled(True)
        self.lbl_time.setText(text)
        self._update_actions()

    def _on_progress(self, i: int, n: int, name: str):
        self.pb.setMaximum(max(1, n))
        self.pb.setValue(i)
        self.pb.setFormat(f"{i}/{n} {name}")
        self.lbl_time.setText(f"[{i}/{n}] {name}")

    def _end_busy(self):
        self._busy = ""
        self.pb.setValue(0)
        self.pb.setFormat("")
        self._update_actions()

    def cancel_work(self):
        """取消：worker 每份开始前看一眼标志，做完手上这份就停。"""
        for w in (self.worker, self.apply_worker, self.pipe_worker):
            if w is not None and w.isRunning():
                w.request_cancel()
        self.btn_cancel.setEnabled(False)
        self.pb.setFormat("正在停…（做完手上这份就停）")

    def _current_src(self) -> str | None:
        row = self.list.currentRow()
        if 0 <= row < len(self.files):
            return str(self.files[row])
        return None

    def edit_roles(self):
        """人工改当前文件的段落类型。"""
        src = self._current_src()
        if not src:
            feedback.notify(self, "先在左边选一份文件，再改段落类型。")
            return
        try:
            doc, _cached = _load_doc(src)
            doc, _auto, _review = _classified(doc, self.overrides.get(src))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "打不开这份文件", f"{Path(src).name}\n{friendly(exc, '打开文件')}")
            return
        dlg = RoleDialog(src, doc, self.overrides.get(src), self)
        if not dlg.exec():
            return
        ov = dlg.result_overrides()
        if ov:
            self.overrides[src] = ov
            self.lbl_time.setText(f"已手工指定 {len(ov)} 段类型")
        else:
            self.overrides.pop(src, None)
            self.lbl_time.setText("已全部恢复自动识别")
        self.run_check()          # 立刻按新类型重查一遍

    def run_check(self):
        if self._busy or (self.worker and self.worker.isRunning()):
            return
        if not self.files:
            return
        profile = self.combo.currentData() or "gb9704"
        self._start_busy("check", "检查中…")
        self.worker = CheckWorker([str(p) for p in self.files], profile, self,
                                  overrides=self.overrides)
        self.worker.progress.connect(self._on_progress)
        self.worker.done.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_done(self, rows, err, warn, ms, cached_n, groups=None):
        self.groups = groups or []
        self.model.set_rows(rows)
        self.table.resizeColumnsToContents()
        self.lbl_sum.setText(f"{len(self.files)} 份｜必改 {err}／建议 {warn}（共 {len(rows)} 项）")
        extra = f"，缓存命中 {cached_n}" if cached_n else ""
        self.lbl_time.setText(f"用时 {ms / 1000:.2f} 秒{extra}")
        cancelled = bool(getattr(self.worker, "was_cancelled", False))
        self._end_busy()
        if cancelled:
            self.lbl_time.setText("已取消，查完的还留着")

    # ---- 导出检查结果 ----
    def _remember_profile(self, _idx=None):
        try:
            key = self.combo.currentData()
            prefs = sysenv.load_prefs() or {}
            if prefs.get("qt_profile") != key:
                prefs["qt_profile"] = key
                sysenv.save_prefs(prefs)
        except Exception:  # noqa: BLE001
            pass

    def export_findings(self):
        if not getattr(self, "groups", None):
            feedback.notify(self, f"还没有检查结果，先点「{T_CHECK}」跑一遍。")
            return
        dflt = str(Path(sysenv.export_dir()) / "检查结果.xlsx")
        path, _f = QFileDialog.getSaveFileName(
            self, "导出检查结果", dflt,
            "Excel 表格 (*.xlsx);;CSV 表格 (*.csv)")
        if not path:
            return
        try:
            if str(path).lower().endswith((".xlsx", ".xlsm")):
                self._export_xlsx(path)
                self.lbl_time.setText(f"已导出：{Path(path).name}")
                return
            import csv as _csv
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = _csv.writer(f)
                w.writerow(["文件", "等级", "位置", "类型", "检查项", "现在", "应为"])
                for fp, fs in self.groups:
                    nm = Path(fp).name
                    if not fs:
                        w.writerow([nm, "无问题", "", "", "", "", ""])
                    for fd in fs:
                        loc = f"第{fd.index + 1}段" if fd.index is not None else "整篇"
                        w.writerow([nm, LEVEL_CN.get(fd.level, fd.level), loc,
                                    ROLE_CN.get(fd.role, fd.role), fd.field,
                                    fd.actual, fd.expected])
            self.lbl_time.setText(f"已导出：{Path(path).name}")
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "导出失败", friendly(exc, "导出检查结果"))

    def _export_xlsx(self, path: str):
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font
        wb = Workbook()
        ws = wb.active
        ws.title = "检查结果"
        head = ["文件", "等级", "位置", "类型", "检查项", "现在", "应为"]
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True)
            c.alignment = Alignment(horizontal="center")
        for fp, fs in self.groups:
            nm = Path(fp).name
            if not fs:
                ws.append([nm, "无问题", "", "", "", "", ""])
            for fd in fs:
                loc = f"第{fd.index + 1}段" if fd.index is not None else "整篇"
                ws.append([nm, LEVEL_CN.get(fd.level, fd.level), loc,
                           ROLE_CN.get(fd.role, fd.role), fd.field, fd.actual, fd.expected])
        for col, w in zip("ABCDEFG", (34, 8, 10, 14, 16, 42, 42)):
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:G{max(1, ws.max_row)}"
        wb.save(path)

    # ---- 一键全流程 ----
    def run_pipeline(self):
        files = [str(p) for p in self.files]
        if not files:
            feedback.notify(self, "还没有文件，先点上方「添加文件…」。")
            return
        if self._busy:
            return
        dlg = PipelineDialog(len(files), self.combo.currentText(), self)
        if dlg.exec() != QDialog.Accepted:
            return
        st = dlg.settings()
        self._pipe_pdf = bool(st["export_pdf"])
        self._start_busy("pipe", "一键全流程中…")
        self.pipe_worker = PipelineWorker(files, self.combo.currentData() or "gb9704",
                                          st["out_dir"], st["export_pdf"], self,
                                          overrides=self.overrides)
        self.pipe_worker.progress.connect(self._on_progress)
        self.pipe_worker.done.connect(self._on_pipe_done)
        self.pipe_worker.failed.connect(lambda m: self._fail("一键全流程失败", m))
        self.pipe_worker.start()

    def _on_pipe_done(self, ok, fail, out_dir):
        cancelled = bool(getattr(self.pipe_worker, "was_cancelled", False))
        pdf = "、以及对应的 PDF" if self._pipe_pdf else ""
        self._end_busy()
        self.lbl_time.setText(f"一键全流程完成 {ok} 份" + (f"，失败 {fail} 份" if fail else ""))
        box = QMessageBox(self)
        box.setWindowTitle("一键全流程完成")
        text = (f"完成 {ok} 份，结果在：{out_dir}\n"
                f"里面有：每份的「{_final_name('原名')}」、体检汇总.docx{pdf}。")
        if cancelled:
            text += "\n（中途取消了，已做完的那几份留着）"
        box.setText(text)
        b_open = box.addButton("打开文件夹", QMessageBox.ActionRole)
        box.addButton("好", QMessageBox.AcceptRole)
        box.exec()
        if box.clickedButton() is b_open:
            QDesktopServices.openUrl(QUrl.fromLocalFile(out_dir))

    # ---- 按排版规范重排 ----
    def _selected_or_all(self) -> list[str]:
        idx = [self.list.row(i) for i in self.list.selectedItems()]
        if idx:
            return [str(self.files[i]) for i in sorted(idx)]
        return [str(p) for p in self.files]

    def run_apply(self):
        if self._busy or (self.apply_worker and self.apply_worker.isRunning()):
            return
        files = self._selected_or_all()
        if not files:
            feedback.notify(self, "还没有文件，先点上方「添加文件…」。")
            return
        dlg = ApplyDialog(files, self.combo.currentText(), self)
        if dlg.exec() != QDialog.Accepted:
            return
        st = dlg.settings()
        if not st["same_dir"] and not st["out_dir"]:
            feedback.notify(self, "选了「指定文件夹」但没填路径，回上一步补上再点开始。")
            return
        self._start_busy("apply", "排版中…")
        self.apply_worker = ApplyWorker(files, self.combo.currentData() or "gb9704",
                                        st["out_dir"], st["same_dir"], st["export_pdf"], self,
                                        overrides=self.overrides)
        self.apply_worker.progress.connect(self._on_progress)
        self.apply_worker.done.connect(self._on_applied)
        self.apply_worker.failed.connect(self._on_apply_failed)
        self.apply_worker.start()

    def _on_applied(self, ok, bad, where):
        cancelled = bool(getattr(self.apply_worker, "was_cancelled", False))
        self._end_busy()
        try:
            if self.list.currentRow() < 0 and self.files:
                self.list.setCurrentRow(0)
            self.prev_mode.setCurrentIndex(1)
            self._preview_current()
        except Exception:  # noqa: BLE001
            pass
        self.lbl_time.setText(f"排版完成 {ok} 份" + (f"，失败 {len(bad)} 份" if bad else "")
                              + ("（已取消）" if cancelled else ""))
        box = QMessageBox(self)
        box.setWindowTitle("排版完成")
        text = f"生成 {ok} 份，放在：{where}"
        if bad:
            text += "\n\n没成功的：\n" + "\n".join(f"· {n}：{m}" for n, m in bad[:8])
        box.setText(text)
        b_open = box.addButton("打开文件夹", QMessageBox.ActionRole)
        box.addButton("好", QMessageBox.AcceptRole)
        box.exec()
        if box.clickedButton() is b_open:
            files = self._selected_or_all()
            target = where if Path(where).is_dir() else (
                str(Path(files[0]).parent) if files else where)
            QDesktopServices.openUrl(QUrl.fromLocalFile(target))

    def _fail(self, title: str, msg):
        self._end_busy()
        self.lbl_time.setText(title)
        QMessageBox.warning(self, title, friendly(msg, title) + "\n\n已经排好的文件不受影响，可以只重试这一个。")

    def _on_apply_failed(self, msg):
        self._fail("排版失败", msg)

    def _on_failed(self, msg):
        self._fail("检查失败", msg)
