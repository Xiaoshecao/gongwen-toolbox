# -*- coding: utf-8 -*-
"""纯 Python 引擎：直接排字写 PDF，不依赖任何办公软件。

支持 docx / xlsx / csv / txt / md；pptx 这类要靠外部引擎。
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from .base import Engine, Unsupported

# 与旧 convert.py 的提示保持一致，别让老用户以为行为变了
_UNSUPPORTED = ("纯 Python 引擎转不了这个格式（支持 docx / xlsx / csv / txt / 图片 / PDF）。\n"
                "演示文稿（pptx/ppt）请把「PDF 引擎」改成「外部引擎」。")


def _pdfwrite():
    from .. import pdfwrite

    return pdfwrite


class PureEngine(Engine):
    name = "pure"
    label = "纯 Python"

    def available(self) -> bool:
        try:
            return bool(_pdfwrite().available())
        except Exception:  # noqa: BLE001  没装 pymupdf 等依赖
            return False

    def to_pdf(self, src: str, dst: str) -> None:
        pdfwrite = _pdfwrite()
        if not pdfwrite.available():
            raise Unsupported(_UNSUPPORTED)

        s = Path(src).suffix.lower()
        if s in {".docx", ".docm", ".dotx"}:
            # 纸张方向/留白交给 reshape 统一处理，这里按原尺寸排
            pdfwrite.docx_to_pdf(src, dst, None)
            return
        if s in {".xlsx", ".xlsm"}:
            pdfwrite.xlsx_to_pdf(src, dst)
            return
        if s in {".txt", ".md"}:
            pdfwrite.text_to_pdf(src, dst)
            return
        if s in {".csv", ".et"}:
            self._csv_to_pdf(src, dst)
            return
        raise Unsupported(_UNSUPPORTED)

    @staticmethod
    def _csv_to_pdf(src: str, dst: str) -> None:
        """csv 先并成 xlsx 再排，避免再写一套表格排版。"""
        import csv as _csv

        import openpyxl

        from ..pdf_engine import txt_guess_encoding

        tmpdir = tempfile.mkdtemp(prefix="gwtyper_csvpdf_")
        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            enc = txt_guess_encoding(src)
            with open(src, "r", encoding=enc, newline="") as fh:
                for row in _csv.reader(fh):
                    ws.append(row)
            tmp = os.path.join(tmpdir, "a.xlsx")
            wb.save(tmp)
            _pdfwrite().xlsx_to_pdf(tmp, dst)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
