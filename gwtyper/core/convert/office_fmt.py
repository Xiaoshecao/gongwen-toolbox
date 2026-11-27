# -*- coding: utf-8 -*-
"""目标 DOCX / XLSX / PPTX：PDF 抽取走 pymupdf，老格式升级走外部引擎。"""
from __future__ import annotations

import os
from pathlib import Path

from .. import pdf_engine, pdfmod
from ..formats import PDF_EXT, suffix
from .base import ConvertError, Options, _cleanup, _need, _tmpdir
from .engine import upgrade


# ------------------------------------------------------------------ 目标 DOCX
def _pdf_to_docx_plain(src: str, out: str) -> None:
    """pdf2docx 不可用时的兜底：逐页抽文字，简单排版成 docx。

    注意别用 `pdf_to_text()` 的返回值去 split("\\n\\n")：那里的每个块都是
    「===== 第 N 页 ===== + 正文」粘在一起，按标记过滤会把正文一起扔掉，
    结果得到一个只有分页符的空文档（而且不报错）。这里改用逐页接口。
    """
    import docx
    from docx.shared import Pt

    d = docx.Document()
    style = d.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(10.5)

    pages = pdf_engine.pdf_pages_text(src)
    total = 0
    for i, page_text in enumerate(pages):
        if i:
            d.add_page_break()
        for line in page_text.splitlines():
            if line.strip():
                d.add_paragraph(line.rstrip())
                total += len(line.strip())
    if total == 0:
        raise ConvertError(
            "这份 PDF 里取不到文字（多半是扫描件，整页都是图片）。\n"
            "可以改用「转成图片」，或者先做 OCR 再转 Word。")
    d.save(out)


def to_docx(src: str, out: str, opt: Options) -> list[str]:
    s = suffix(src)
    if s in PDF_EXT:
        # 优先 pdf2docx（能还原表格和大致版式）；它没打包或失败时，
        # 退到「逐页抽文字」——这条只保证文字不丢，版式要自己再排一遍。
        # 注意 pdf2docx 依赖 numpy/opencv，打包时被排除了，所以实际
        # 走的多半是兜底那条，要提前告诉用户。
        try:
            pdf_engine.pdf_to_docx(src, out)
            _need(out)
        except Exception:  # noqa: BLE001
            _pdf_to_docx_plain(src, out)
            _need(out)
            opt.extra["pdf_to_docx_plain"] = True
        return [out]
    # doc/rtf/wps -> docx 交给办公软件，保留版式
    try:
        upgrade(src, out)
    except Exception as exc:  # noqa: BLE001
        raise ConvertError(f"转换为 DOCX 失败：{exc}") from exc
    _need(out)
    return [out]


# ------------------------------------------------------------------ 目标 XLSX
def _pdf_tables_to_xlsx(src: str, out: str) -> int:
    import openpyxl

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    count = 0
    with pdfmod.load().open(src) as doc:
        for pno, page in enumerate(doc, start=1):
            tables = []
            if hasattr(page, "find_tables"):
                try:
                    tables = page.find_tables().tables
                except Exception:  # noqa: BLE001
                    tables = []
            if not tables:
                continue
            for tno, table in enumerate(tables, start=1):
                rows = table.extract() or []
                if not rows:
                    continue
                ws = wb.create_sheet(f"第{pno}页_{tno}")
                for row in rows:
                    ws.append(["" if c is None else str(c) for c in row])
                count += 1
    if count == 0:
        raise ConvertError("这一页里没识别到表格")
    wb.save(out)
    return count


def _pdf_text_to_xlsx(src: str, out: str) -> None:
    """没有表格结构时，按行拆成两列兜底，至少能编辑。"""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "文字"
    ws.append(["页码", "内容"])
    with pdfmod.load().open(src) as doc:
        for pno, page in enumerate(doc, start=1):
            for line in page.get_text("text").splitlines():
                if line.strip():
                    ws.append([pno, line.strip()])
    wb.save(out)


def to_xlsx(src: str, out: str, opt: Options) -> list[str]:
    s = suffix(src)
    if s in PDF_EXT:
        try:
            _pdf_tables_to_xlsx(src, out)
        except ConvertError:
            _pdf_text_to_xlsx(src, out)
        _need(out)
        return [out]
    if s in {".xls", ".et"}:
        try:
            upgrade(src, out, kind="xlsx")
        except Exception as exc:  # noqa: BLE001
            raise ConvertError(f"转换为 XLSX 失败：{exc}") from exc
        _need(out)
        return [out]
    if s == ".csv":
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        enc = pdf_engine.txt_guess_encoding(src)
        with open(src, "r", encoding=enc, newline="") as fh:
            import csv as _csv

            for row in _csv.reader(fh):
                ws.append(row)
        wb.save(out)
        _need(out)
        return [out]
    raise ConvertError(f"不支持 {s} 转 XLSX")


# ------------------------------------------------------------------ 目标 PPTX
def to_pptx(src: str, out: str, opt: Options) -> list[str]:
    s = suffix(src)
    if s in PDF_EXT:
        from pptx import Presentation
        from pptx.util import Emu, Inches

        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        blank = prs.slide_layouts[6]
        with pdfmod.load().open(src) as doc:
            for page in doc:
                pix = page.get_pixmap(dpi=opt.dpi, alpha=False)
                img_path = str(Path(out).with_suffix(f".p{page.number + 1}.png"))
                pix.save(img_path)
                slide = prs.slides.add_slide(blank)
                # 按原始比例居中铺满，避免拉伸变形
                pw, ph = pix.width, pix.height
                box_w, box_h = prs.slide_width, prs.slide_height
                scale = min(box_w / pw, box_h / ph)
                w, h = int(pw * scale), int(ph * scale)
                left, top = int((box_w - w) / 2), int((box_h - h) / 2)
                slide.shapes.add_picture(img_path, Emu(left), Emu(top), Emu(w), Emu(h))
                try:
                    os.remove(img_path)
                except OSError:
                    pass
        prs.save(out)
        _need(out)
        return [out]
    try:
        upgrade(src, out, kind="pptx")
    except Exception as exc:  # noqa: BLE001
        raise ConvertError(f"转换为 PPTX 失败：{exc}") from exc
    _need(out)
    return [out]
