# -*- coding: utf-8 -*-
"""主窗口：左侧竖排菜单 + 右侧页面堆栈。

页面清单集中在模块级 PAGES，加页只需在这里加一条，不再改 if/elif。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMainWindow, QStackedWidget,
                               QStatusBar, QVBoxLayout, QWidget)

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
        ("公文排版", _safe(_f_format, "FormatPage")),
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
    # 公文排版（工作区：3 个 tab 合成 1 条侧栏）
    PageSpec("workspace", "公文排版", "公文排版", _f_workspace),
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
    PageSpec("mask", "脱敏打码", "批量处理", _f_mask),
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
        self.resize(1360, 860)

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
            self.stack.addWidget(_safe(spec.factory, spec.title))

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

        sb = QStatusBar()
        sb.showMessage("就绪")
        self.setStatusBar(sb)

        # 默认停在第一页
        self.sidebar.select(0)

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
