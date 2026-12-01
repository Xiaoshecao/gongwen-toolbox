# -*- coding: utf-8 -*-
"""UI 交互守卫：字号可调、侧栏分组不重复、术语唯一来源。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.dirname(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from PySide6.QtWidgets import QApplication, QLabel

from ui import theme
from ui.sidebar import Sidebar
from ui.strings import TERM_TABLE, term


def _app():
    return QApplication.instance() or QApplication([])


def test_font_scale_grows_hint():
    _app()
    base = theme.T["hint"]
    try:
        theme.apply_scale(1.3)
        assert theme.T["hint"] > base
        assert theme.T["body"] > 13
    finally:
        theme.apply_scale(1.0)
    assert theme.T["hint"] == base


def test_single_page_group_has_no_duplicate_title():
    _app()
    sb = Sidebar([("公文排版", ["一键排版"]), ("文档处理", ["OCR 识别", "PDF 工具箱"])])
    labels = [w for w in sb.findChildren(QLabel) if w.objectName() == "NavGroup"]
    texts = [w.text() for w in labels]
    assert "公文排版" not in texts, f"单页分组不应重复打标题：{texts}"
    assert "文档处理" in texts


def test_terms_come_from_one_table():
    assert term("格式标准") == "排版规范"
    assert term("段落角色") == "段落类型"
    assert TERM_TABLE["格式标准"] == "排版规范"
