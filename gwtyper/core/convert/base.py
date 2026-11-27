# -*- coding: utf-8 -*-
"""转换子包的公共件：异常、选项、临时目录工具。

签名与默认值从旧 convert.py 原样保留，外部调用方无需改动。
"""
from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field


class ConvertError(RuntimeError):
    """转换失败，消息直接展示给用户。"""


@dataclass
class Options:
    dpi: int = 150
    split_every: int = 1
    merge: bool = False
    keep_source: bool = True
    extra: dict = field(default_factory=dict)
    # 转 PDF 时的版面选项（见 pdf_engine.reshape_pdf）
    orientation: str = "auto"        # auto / portrait / landscape
    margin_mm: float = 0.0           # 四周留白，毫米
    rotate_content: bool = False     # 横竖互换时把内容转 90°
    # 用哪个 PDF 引擎：pure=纯 Python（不依赖办公软件）/ external=WPS·Office·LibreOffice
    # auto = 先试外部引擎，不行再退纯 Python
    pdf_engine: str = "auto"

    def wants_reshape(self) -> bool:
        return self.orientation != "auto" or self.margin_mm > 0


def _need(out: str) -> None:
    if not os.path.exists(out) or os.path.getsize(out) == 0:
        raise ConvertError("转换没有产生有效文件")


def _tmpdir(prefix: str) -> str:
    return tempfile.mkdtemp(prefix=prefix)


def _cleanup(dirpath: str) -> None:
    try:
        for name in os.listdir(dirpath):
            try:
                os.remove(os.path.join(dirpath, name))
            except OSError:
                pass
        os.rmdir(dirpath)
    except OSError:
        pass
