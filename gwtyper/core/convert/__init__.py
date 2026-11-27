# -*- coding: utf-8 -*-
"""格式转换子包：对外 API 与旧的 core/convert.py 完全一致。

    from gwtyper.core import convert as cv
    cv.convert(src, "PDF", out_dir, cv.Options())
    cv.to_pdf(...) / cv.merge_many(...) / cv.reshape(...) …
"""
from __future__ import annotations

import os
import traceback

# 旧 convert.py 顶层导入过的名字，这里照样保留，外部按 cv.TARGETS 之类引用不会断
from ..formats import (  # noqa: F401
    IMAGE_EXT,
    PDF_EXT,
    TARGETS,
    out_name,
    suffix,
)
from .base import ConvertError, Options, _cleanup, _need, _tmpdir  # noqa: F401
from .office_fmt import to_docx, to_pptx, to_xlsx
from .pdf import images_to_one_pdf, merge_many, merge_to_pdf, reshape, to_pdf
from .text_fmt import to_csv, to_images, to_txt

__all__ = [
    "ConvertError", "Options",
    "convert", "to_pdf", "to_docx", "to_xlsx", "to_pptx", "to_txt",
    "to_csv", "to_images", "images_to_one_pdf", "merge_to_pdf",
    "merge_many", "reshape",
]


# ------------------------------------------------------------------ 入口
def convert(src: str, target: str, out_dir: str, opt: Options | None = None) -> list[str]:
    """转换单个文件，返回生成的文件列表。失败抛 ConvertError。"""
    opt = opt or Options()
    if not os.path.exists(src):
        raise ConvertError("文件不存在或已被移动")
    os.makedirs(out_dir, exist_ok=True)
    dst = str(out_name(src, target, out_dir))

    try:
        if target == "PDF":
            return to_pdf(src, dst, opt)
        if target == "DOCX":
            return to_docx(src, dst, opt)
        if target == "XLSX":
            return to_xlsx(src, dst, opt)
        if target == "PPTX":
            return to_pptx(src, dst, opt)
        if target == "TXT":
            return to_txt(src, dst, opt)
        if target == "CSV":
            return to_csv(src, dst, opt)
        if target in ("PNG", "JPG"):
            return to_images(src, out_dir, target.lower(), opt)
        raise ConvertError(f"未知目标格式 {target}")
    except ConvertError:
        raise
    except Exception as exc:  # noqa: BLE001
        # 把底层异常收敛成一句人话，详细堆栈留在 extra 里
        raise ConvertError(f"转换失败：{exc}\n{traceback.format_exc(limit=2)}") from exc
