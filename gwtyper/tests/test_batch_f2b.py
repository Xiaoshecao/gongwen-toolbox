# -*- coding: utf-8 -*-
"""去重后的公共实现：两个上传类的面板共用一个 mixin，human_size 只有一个定义。"""
from __future__ import annotations

import ast
from pathlib import Path

from gwtyper.core.imgpress import human_size
from gwtyper.ui import _pane_common, convert_pane, ocr_pane
from gwtyper.ui.convert_pane import ConvertPane
from gwtyper.ui.ocr_pane import OcrPane

ROOT = Path(__file__).resolve().parents[2]


def test_pane_common_shared_by_both_panes():
    for cls in (ConvertPane, OcrPane):
        assert _pane_common.PaneCommonMixin in cls.__mro__, f"{cls.__name__} 没继承 PaneCommonMixin"
    for owner in (ConvertPane, OcrPane):
        for name in ("_build", "_refresh_count", "_set_busy"):
            assert name not in owner.__dict__, f"{owner.__name__} 里还留着 {name}，应当共用 mixin"


def test_human_size_has_single_definition():
    assert convert_pane.human_size is human_size
    assert ocr_pane is not None
    assert human_size(3 * 1024 * 1024) == "3.0 MB"
    assert human_size(512) == "512 B"


def test_pdf_engine_has_no_silent_pass():
    """静默 except: pass 会让「临时文件删不掉」这类问题无声无息。"""
    src = (ROOT / "gwtyper" / "core" / "pdf_engine.py").read_text(encoding="utf-8")
    silent = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.ExceptHandler) and len(node.body) == 1:
            if isinstance(node.body[0], ast.Pass):
                silent.append(node.lineno)
    assert not silent, f"pdf_engine.py 还有静默 pass：行 {silent}"
