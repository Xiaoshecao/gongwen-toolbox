# -*- coding: utf-8 -*-
"""主窗口：左侧竖排菜单 + 右侧页面堆栈。

页面清单集中在模块级 PAGES，加页只需在这里加一条，不再改 if/elif。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QProgressBar, QPushButton, QStackedWidget,
                               QStatusBar, QVBoxLayout, QWidget)

from . import a11y
from .about import AboutDialog
from .sidebar import Sidebar


@dataclass(frozen=True)
class PageSpec:
    """一条页面注册记录：key 稳定标识，title 侧栏标题，group 所属导航组，factory 惰性建页。"""

    key: str
    title: str
    group: str
    factory: Callable[[], QWidget]


class ErrorPage(QWidget):
    """某一页加载失败时的兜底页，避免整窗起不来。"""

    def __init__(self, name: str, err: str):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 24, 24, 24)
        t = QLabel(f"「{name}」这一页没能加载")
        t.setObjectName("H2")
        d = QLabel(err)
        d.setWordWrap(True)
        d.setObjectName("Muted")
        v.addWidget(t)
        v.addWidget(d)
        v.addStretch(1)


def _safe(factory, name: str):
    try:
        return factory()
    except Exception:  # noqa: BLE001
        import logging, traceback
        logging.exception("页面加载失败：%s", name)
        return ErrorPage(name, traceback.format_exc(limit=3))


# ---------------------------------------------------------------- 页面工厂（惰性导入）
def _f_workspace():
    from .workspace import WorkspacePage
    return WorkspacePage([
        ("一键排版", _safe(_f_format, "FormatPage")),
        ("表格排版", _safe(_f_table, "TablePage")),
        ("模板库", _safe(_f_template, "TemplatePage")),
    ])


def _f_format():
    from pages.format_page import FormatPage
    return FormatPage()


def _f_table():
    from pages.table_page import TablePage
    return TablePage()


def _f_template():
    from pages.template_page import TemplatePage
    return TemplatePage()


def _f_convert():
    from pages.convert_page import ConvertPage
    return ConvertPage()


def _f_merge():
    from pages.split_merge_page import SplitMergePage
    return SplitMergePage(which="merge")


def _f_split():
    from pages.split_merge_page import SplitMergePage
    return SplitMergePage(which="split")


def _f_ocr():
    from pages.ocr_page import OcrPage
    return OcrPage()


def _f_pdf():
    from pages.pdf_tools_page import PdfToolsPage
    return PdfToolsPage()


def _f_rename():
    from pages.tools_pages import RenamePage
    return RenamePage()


def _f_imgcompress():
    from pages.batch_pages import ImageCompressPage
    return ImageCompressPage()


def _f_dup():
    from pages.batch_pages import DupPage
    return DupPage()


def _f_deskew():
    from pages.tools_pages import DeskewPage
    return DeskewPage()


def _f_watermark():
    from pages.batch_pages import WatermarkPage
    return WatermarkPage()


def _f_mask():
    from pages.batch_pages import MaskPage
    return MaskPage()


def _f_mergetable():
    from pages.batch_pages import MergeTablePage
    return MergeTablePage()


def _f_printcheck():
    from pages.batch_pages import PrintCheckPage
    return PrintCheckPage()


def _f_stat():
    from pages.tools_pages import StatPage
    return StatPage()


def _f_form():
    from pages.tools_pages import FormPage
    return FormPage()


def _f_checklist():
    from pages.checklist_page import ChecklistPage
    return ChecklistPage()


def _f_listdiff():
    from pages.batch_pages import ListDiffPage
    return ListDiffPage()


# ---------------------------------------------------------------- 页面注册表（5 组 18 项）
PAGES: list[PageSpec] = [
    # 公文排版（工作区：3 个 tab 合成 1 条侧栏；首条不设分组标题，避免「公文排版」同屏多次）
    PageSpec("workspace", "公文排版", "", _f_workspace),
    # 文档处理
    PageSpec("convert", "格式转换", "文档处理", _f_convert),
    PageSpec("merge", "文档合并", "文档处理", _f_merge),
    PageSpec("split", "文档拆分", "文档处理", _f_split),
    PageSpec("ocr", "OCR 识别", "文档处理", _f_ocr),
    PageSpec("pdf", "PDF 工具箱", "文档处理", _f_pdf),
    # 批量处理
    PageSpec("rename", "批量重命名", "批量处理", _f_rename),
    PageSpec("imgzip", "图片压缩", "批量处理", _f_imgcompress),
    PageSpec("dup", "文件查重", "批量处理", _f_dup),
    PageSpec("deskew", "扫描件摆正", "批量处理", _f_deskew),
    PageSpec("watermark", "加水印", "批量处理", _f_watermark),
    PageSpec("mask", "敏感信息打码", "批量处理", _f_mask),
    PageSpec("mergetable", "数据汇总", "批量处理", _f_mergetable),
    PageSpec("printcheck", "打印前检查", "批量处理", _f_printcheck),
    # 生成小工具
    PageSpec("stat", "字数统计", "生成小工具", _f_stat),
    PageSpec("form", "签到表·交接单", "生成小工具", _f_form),
    # 材料管理
    PageSpec("checklist", "材料上交", "材料管理", _f_checklist),
    PageSpec("listdiff", "名单比对", "材料管理", _f_listdiff),
]


def _nav_spec() -> list[tuple[str, list[str]]]:
    """由 PAGES 顺序推导侧栏分组结构（连续同组归为一组）。"""
    spec: list[tuple[str, list[str]]] = []
    for p in PAGES:
        if not spec or spec[-1][0] != p.group:
            spec.append((p.group, []))
        spec[-1][1].append(p.title)
    return spec


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        from .about import _app_version
        self.setWindowTitle(f"公文工具箱 {_app_version()}（Qt 版）")
        # #14 高 DPI：150%/200% 时屏幕逻辑尺寸会缩小，窗口按可用区域的 90% 收，
        # 否则 1360 宽的窗口放到 200% 缩放的 1920 屏上右边会被切掉。
        geo = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1360, int(geo.width() * 0.9)), min(860, int(geo.height() * 0.88)))
        self.setMinimumSize(760, 520)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        head = QWidget()
        hv = QVBoxLayout(head)
        hv.setContentsMargins(20, 14, 20, 10)
        hv.setSpacing(2)
        t = QLabel("公文工具箱")
        t.setObjectName("H1")
        sub = QLabel("公文排版 · 文档处理 · 批量处理 · 生成小工具 · 材料管理")
        sub.setObjectName("Muted")
        hv.addWidget(t)
        hv.addWidget(sub)
        root.addWidget(head)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.sidebar = Sidebar(_nav_spec())
        self.stack = QStackedWidget()

        # 循环创建页面，顺序与 PAGES 一致 → 侧栏索引即堆栈索引
        for spec in PAGES:
            page = _safe(spec.factory, spec.title)
            self.stack.addWidget(page)
            a11y.install_page(page)          # #14：每页 Tab 链 + Ctrl+Return/Ctrl+O
        a11y.install_nav(self.sidebar)

        row.addWidget(self.sidebar)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(14, 6, 14, 10)
        hl.addWidget(self.stack)
        row.addWidget(holder, 1)
        root.addLayout(row, 1)
        try:                       # 恢复上次窗口大小/位置
            from gwtyper.core import sysenv
            g = (sysenv.load_prefs() or {}).get("qt_geometry")
            if g:
                self.restoreGeometry(bytes.fromhex(g))
        except Exception:  # noqa: BLE001
            pass
        self.setCentralWidget(central)

        self.sidebar.currentChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.aboutClicked.connect(self.show_about)

        # —— 状态栏：左侧一行文字，右侧进度条 + 打开文件夹。所有成功反馈都走这里，不再弹框 ——
        sb = QStatusBar()
        sb.setSizeGripEnabled(False)
        self._sb_label = QLabel("就绪")
        self._sb_label.setObjectName("Muted")
        sb.addWidget(self._sb_label, 1)
        self._pb = QProgressBar()
        self._pb.setFixedWidth(160)
        self._pb.setTextVisible(False)
        self._pb.setVisible(False)
        sb.addPermanentWidget(self._pb)
        self._btn_open = QPushButton("打开文件夹")
        self._btn_open.setFlat(True)
        self._btn_open.setCursor(Qt.PointingHandCursor)
        self._btn_open.setVisible(False)
        self._btn_open.clicked.connect(self.open_last_dir)
        sb.addPermanentWidget(self._btn_open)
        self.setStatusBar(sb)
        self._last_dir = None
        self._msg_timer = QTimer(self)
        self._msg_timer.setSingleShot(True)
        self._msg_timer.timeout.connect(self._status_idle)

        self._build_menus()
        self._build_intro()

        # 默认停在第一页
        self.sidebar.select(0)

    # ------------------------------------------------------------ 非阻塞反馈
    def notify(self, text: str, folder=None, ms: int = 6000) -> None:
        """成功/轻提示：状态栏一行字 + 可选「打开文件夹」，不打断操作。"""
        self._sb_label.setText(str(text))
        self._pb.setVisible(False)
        if folder:
            self._last_dir = str(folder)
            self._btn_open.setVisible(True)
        else:
            self._btn_open.setVisible(False)
        self._msg_timer.start(max(1500, int(ms)))

    def busy(self, text: str, value=None, maximum=None) -> None:
        """进度：状态栏文字 + 进度条；value 为 None 时只显示文字。"""
        self._msg_timer.stop()
        self._sb_label.setText(str(text))
        self._btn_open.setVisible(False)
        if value is None:
            self._pb.setVisible(False)
            return
        self._pb.setVisible(True)
        if maximum is not None:
            self._pb.setRange(0, max(1, int(maximum)))
        self._pb.setValue(int(value))

    def _status_idle(self) -> None:
        self._sb_label.setText("就绪")
        self._pb.setVisible(False)

    def open_last_dir(self) -> None:
        if self._last_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._last_dir))

    def _open_export_dir(self) -> None:
        try:
            from gwtyper.core import sysenv
            d = str(sysenv.export_dir())
        except Exception:  # noqa: BLE001
            d = str(Path.home())
        Path(d).mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(d))

    # ------------------------------------------------------------ 菜单与快捷键
    def _build_menus(self) -> None:
        from . import theme as _theme
        mb = self.menuBar()
        m_file = mb.addMenu("文件(&F)")
        a = QAction("打开导出文件夹", self)
        a.setShortcut(QKeySequence("Ctrl+Shift+O"))
        a.triggered.connect(self._open_export_dir)
        m_file.addAction(a)
        m_file.addSeparator()
        q = QAction("退出", self)
        q.setShortcut(QKeySequence("Ctrl+Q"))
        q.triggered.connect(self.close)
        m_file.addAction(q)

        m_view = mb.addMenu("显示(&V)")
        # #14 主题：浅色/深色/跟随系统
        ts = m_view.addMenu("主题")
        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)
        cur_pref = (QApplication.instance().property("gw_theme_pref") or "system")
        for label, pref in (("跟随系统", "system"), ("浅色", "light"), ("深色", "dark")):
            act = QAction(label, self, checkable=True)
            act.setChecked(cur_pref == pref)
            act.triggered.connect(lambda _=False, pp=pref: self.set_color_scheme(pp))
            self._theme_group.addAction(act)
            ts.addAction(act)
        m_view.addSeparator()
        fs = m_view.addMenu("字号")
        self._font_group = QActionGroup(self)
        self._font_group.setExclusive(True)
        for label, k in _theme.FONT_SCALES:
            act = QAction(label, self, checkable=True)
            act.setChecked(abs(_theme.SCALE - k) < 1e-6)
            act.triggered.connect(lambda _=False, kk=k: self.set_font_scale(kk))
            self._font_group.addAction(act)
            fs.addAction(act)
        fs.addSeparator()
        m_view.addAction(self._page_action("下一个功能", "Ctrl+]", 1))
        m_view.addAction(self._page_action("上一个功能", "Ctrl+[", -1))
        m_view.addSeparator()
        a_big = QAction("放大字号", self)
        a_big.setShortcut(QKeySequence("Ctrl+="))
        a_big.triggered.connect(lambda: self._bump_scale(1))
        m_view.addAction(a_big)
        a_small = QAction("缩小字号", self)
        a_small.setShortcut(QKeySequence("Ctrl+-"))
        a_small.triggered.connect(lambda: self._bump_scale(-1))
        m_view.addAction(a_small)

        m_help = mb.addMenu("帮助(&H)")
        h1 = QAction("快速上手", self)
        h1.setShortcut(QKeySequence("F1"))
        h1.triggered.connect(self.show_help)
        m_help.addAction(h1)
        h2 = QAction("快捷键一览", self)
        h2.triggered.connect(self.show_shortcuts)
        m_help.addAction(h2)
        m_help.addSeparator()
        h3 = QAction("关于公文工具箱", self)
        h3.triggered.connect(self.show_about)
        m_help.addAction(h3)

    def _page_action(self, text: str, keys: str, step: int) -> QAction:
        act = QAction(text, self)
        act.setShortcut(QKeySequence(keys))
        act.triggered.connect(lambda: self._step_page(step))
        return act

    def _step_page(self, step: int) -> None:
        n = self.stack.count()
        if n:
            self.sidebar.select((self.stack.currentIndex() + step) % n)

    def _bump_scale(self, step: int) -> None:
        """Ctrl+= / Ctrl+- ：在「标准/大/特大」之间调一档。"""
        from . import theme as _theme
        scales = [k for _l, k in _theme.FONT_SCALES]
        cur = min(range(len(scales)), key=lambda i: abs(scales[i] - _theme.SCALE))
        nxt = max(0, min(len(scales) - 1, cur + step))
        self.set_font_scale(scales[nxt])

    def set_font_scale(self, k: float) -> None:
        from . import theme as _theme
        _theme.apply_scale(k)
        QApplication.instance().setStyleSheet(_theme.stylesheet())
        for act in self._font_group.actions():
            act.setChecked(abs(_theme.SCALE - float(k)) < 1e-6)
        try:
            from gwtyper.core import sysenv
            prefs = sysenv.load_prefs() or {}
            prefs["font_scale"] = _theme.SCALE
            sysenv.save_prefs(prefs)
        except Exception:  # noqa: BLE001
            pass

    def set_color_scheme(self, pref: str) -> None:
        """#14 主题：system/light/dark；跟随系统时由 main.py 监听系统切换。"""
        from . import theme as _theme
        pref = (pref or "system").lower()
        name = _theme.resolve_theme(pref)
        _theme.set_theme(name)
        app = QApplication.instance()
        app.setProperty("gw_theme_pref", pref)
        app.setStyleSheet(_theme.stylesheet())
        for act in self._theme_group.actions():
            act.setChecked(act.text() == {"system": "跟随系统", "light": "浅色", "dark": "深色"}[pref])
        try:
            from gwtyper.core import sysenv
            prefs = sysenv.load_prefs() or {}
            prefs["theme"] = pref
            sysenv.save_prefs(prefs)
        except Exception:  # noqa: BLE001
            pass

    def show_help(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("快速上手")
        box.setText("三步完成一次排版")
        box.setInformativeText(
            "1. 左侧选一个功能（首页是「一键排版」）。\n"
            "2. 左侧「添加文件…」选要处理的文件，或直接拖进来。\n"
            "3. 点右下角蓝色按钮开始；结果看右侧，完成后状态栏会出现「打开文件夹」。\n\n"
            "其它常用：F1 打开本说明；显示→字号 可放大字；"
            "Ctrl+] / Ctrl+[ 切换功能；Esc 清空搜索框。"
        )
        box.setStandardButtons(QMessageBox.Ok)
        box.exec()

    def show_shortcuts(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("快捷键一览")
        box.setText("常用快捷键")
        box.setInformativeText(
            "Ctrl+O  添加文件（在文件列表里）\n"
            "Delete  移除选中的文件\n"
            "F1      快速上手\n"
            "Ctrl+] / Ctrl+[  下一个 / 上一个功能\n"
            "Ctrl+= / Ctrl+-  放大 / 缩小字号\n"
            "Ctrl+Shift+O  打开导出文件夹\n"
            "Ctrl+Q  退出\n"
            "Esc     清空搜索框"
        )
        box.setStandardButtons(QMessageBox.Ok)
        box.exec()

    # ------------------------------------------------------------ 首次引导
    def _build_intro(self) -> None:
        try:
            from gwtyper.core import sysenv
            seen = bool((sysenv.load_prefs() or {}).get("seen_intro"))
        except Exception:  # noqa: BLE001
            seen = True
        if seen:
            return
        bar = QFrame()
        bar.setObjectName("IntroBar")
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(12, 8, 12, 8)
        hl.setSpacing(8)
        lab = QLabel("第一次用？① 左侧选功能  ② 添加文件  ③ 点蓝色按钮，结果在右侧看。")
        lab.setObjectName("Caption")
        lab.setWordWrap(True)
        hl.addWidget(lab, 1)
        btn = QPushButton("知道了")
        btn.setObjectName("Link")
        btn.setFlat(True)
        btn.setCursor(Qt.PointingHandCursor)
        hl.addWidget(btn)
        self._intro = bar
        # 插到页面区域上方（header 之后）
        lay = self.centralWidget().layout()
        lay.insertWidget(1, bar)

        def _dismiss():
            bar.setVisible(False)
            try:
                from gwtyper.core import sysenv
                prefs = sysenv.load_prefs() or {}
                prefs["seen_intro"] = True
                sysenv.save_prefs(prefs)
            except Exception:  # noqa: BLE001
                pass

        btn.clicked.connect(_dismiss)

    def show_about(self):
        AboutDialog(self).exec()

    def closeEvent(self, ev):  # noqa: N802
        try:
            from gwtyper.core import sysenv
            prefs = sysenv.load_prefs() or {}
            prefs["qt_geometry"] = bytes(self.saveGeometry()).hex()
            sysenv.save_prefs(prefs)
        except Exception:  # noqa: BLE001
            pass
        super().closeEvent(ev)
