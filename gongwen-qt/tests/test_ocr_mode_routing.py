# -*- coding: utf-8 -*-
"""Smoke：确认 OcrWorker 在 docx_layout 模式下真的走版式分支，而不是识别成纯文本。

对应 UX 体检 P0-1 / 任务 #8 验收第③条：
- docx_text  -> ocr.recognize + text_to_docx（保存纯文字）
- docx_layout-> ocr.to_docx（保留版面）
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.dirname(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from PySide6.QtWidgets import QApplication

from pages import ocr_page


def _app():
    return QApplication.instance() or QApplication([])


def test_docx_layout_uses_layout_branch(tmp_path, monkeypatch):
    _app()
    calls = []

    def fake_to_docx(src, out, dpi=300, page_size=None, progress=None):
        calls.append(("to_docx", str(src), str(out)))
        with open(out, "wb") as f:
            f.write(b"PK\x03\x04layout")
        return {"out": out, "pages": 1}

    def fake_recognize(src, dpi=300):
        calls.append(("recognize", str(src)))
        return {"text": "纯文本"}

    monkeypatch.setattr(ocr_page.ocr, "to_docx", fake_to_docx)
    monkeypatch.setattr(ocr_page.ocr, "recognize", fake_recognize)

    src = tmp_path / "scan.png"
    src.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    out_dir = tmp_path / "out"
    out_dir.mkdir()

    got = {}
    w = ocr_page.OcrWorker([str(src)], "docx_layout", 300, str(out_dir))
    w.one.connect(lambda f, mode, res: got.update(mode=mode, res=res))
    w.run()  # 直接跑线程体，避免事件循环

    assert calls and calls[0][0] == "to_docx", f"应走版式分支，实际调用：{calls}"
    assert got.get("mode") == "docx_layout_done"
    assert (out_dir / "scan.docx").exists()


def test_docx_text_uses_plain_branch(tmp_path, monkeypatch):
    _app()
    calls = []

    def fake_recognize(src, dpi=300):
        calls.append(("recognize", str(src)))
        return {"text": "纯文本"}

    def fake_text_to_docx(text, out):
        calls.append(("text_to_docx", str(out)))
        with open(out, "wb") as f:
            f.write(b"PK\x03\x04plain")

    monkeypatch.setattr(ocr_page.ocr, "recognize", fake_recognize)
    monkeypatch.setattr(ocr_page.ocr, "text_to_docx", fake_text_to_docx, raising=False)

    src = tmp_path / "scan.png"
    src.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    w = ocr_page.OcrWorker([str(src)], "docx_text", 300, str(tmp_path))
    w.run()
    assert calls[0][0] == "recognize"
