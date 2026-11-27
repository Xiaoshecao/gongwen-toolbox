# -*- coding: utf-8 -*-
"""目标 TXT / CSV / 图片。"""
from __future__ import annotations

import os
from pathlib import Path

from .. import pdf_engine
from ..formats import PDF_EXT, suffix
from .base import ConvertError, Options, _cleanup, _need, _tmpdir
from .engine import external_pdf, upgrade


# ------------------------------------------------------------------ 目标 TXT / CSV
def to_txt(src: str, out: str, opt: Options) -> list[str]:
    s = suffix(src)
    if s in PDF_EXT:
        text = pdf_engine.pdf_to_text(src)
    elif s in {".docx", ".docm", ".dotx"}:
        text = pdf_engine.docx_to_text(src)
    elif s in {".xlsx", ".xlsm"}:
        text = pdf_engine.xlsx_to_text(src)
    elif s in {".pptx", ".ppsx"}:
        text = pdf_engine.pptx_to_text(src)
    elif s in {".txt", ".md", ".rtf"}:
        enc = pdf_engine.txt_guess_encoding(src)
        text = Path(src).read_text(encoding=enc, errors="replace")
    else:
        # 老格式先升到新格式再抽文字
        tmpdir = _tmpdir("gwtyper_txt_")
        try:
            if s in {".doc", ".wps", ".dot"}:
                tmp = os.path.join(tmpdir, "a.docx")
                upgrade(src, tmp, kind="docx")
                text = pdf_engine.docx_to_text(tmp)
            elif s in {".xls", ".et"}:
                tmp = os.path.join(tmpdir, "a.xlsx")
                upgrade(src, tmp, kind="xlsx")
                text = pdf_engine.xlsx_to_text(tmp)
            elif s in {".ppt", ".pps", ".dps"}:
                tmp = os.path.join(tmpdir, "a.pptx")
                upgrade(src, tmp, kind="pptx")
                text = pdf_engine.pptx_to_text(tmp)
            else:
                raise ConvertError(f"不支持 {s} 转 TXT")
        finally:
            _cleanup(tmpdir)
    Path(out).write_text(text, encoding="utf-8-sig")
    _need(out)
    return [out]


def to_csv(src: str, out: str, opt: Options) -> list[str]:
    s = suffix(src)
    if s in {".xlsx", ".xlsm"}:
        pdf_engine.xlsx_to_csv(src, out)
    elif s in {".xls", ".et"}:
        tmpdir = _tmpdir("gwtyper_csv_")
        try:
            tmp = os.path.join(tmpdir, "a.xlsx")
            upgrade(src, tmp, kind="xlsx")
            pdf_engine.xlsx_to_csv(tmp, out)
        finally:
            _cleanup(tmpdir)
    else:
        raise ConvertError(f"不支持 {s} 转 CSV")
    _need(out)
    return [out]


# ------------------------------------------------------------------ 目标图片
def to_images(src: str, out_dir: str, fmt: str, opt: Options) -> list[str]:
    s = suffix(src)
    if s in PDF_EXT:
        made = pdf_engine.pdf_to_images(src, out_dir, fmt, opt.dpi)
    elif s in {".pptx", ".ppsx", ".ppt", ".pps", ".dps"}:
        if s in {".ppt", ".pps", ".dps"}:
            tmpdir = _tmpdir("gwtyper_img_")
            try:
                tmp_pdf = os.path.join(tmpdir, "a.pdf")
                external_pdf(src, tmp_pdf)
                made = pdf_engine.pdf_to_images(tmp_pdf, out_dir, fmt, opt.dpi)
            finally:
                _cleanup(tmpdir)
        else:
            tmp_pdf = str(Path(out_dir) / f".{Path(src).stem}_tmp.pdf")
            external_pdf(src, tmp_pdf)
            try:
                made = pdf_engine.pdf_to_images(tmp_pdf, out_dir, fmt, opt.dpi)
            finally:
                try:
                    os.remove(tmp_pdf)
                except OSError:
                    pass
    else:
        raise ConvertError(f"不支持 {s} 转图片")
    if not made:
        raise ConvertError("没有导出任何页面")
    return made
