# -*- coding: utf-8 -*-
"""Windows COM 引擎：WPS / Microsoft Office。

进程与实例管理仍在 office / platform.win_com 里，这里只做接口适配。
产物先写目标同盘的临时文件，成功才替换过去，失败不会毁掉已有文件。
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Callable

from .. import office
from .base import Engine, EngineError


def _atomic(convert: Callable[[Path, Path], None], src: str, dst: str) -> None:
    dst_p = Path(dst)
    dst_p.parent.mkdir(parents=True, exist_ok=True)
    # 临时目录和目标同盘：os.replace 不能跨驱动器
    tmpdir = Path(tempfile.mkdtemp(prefix=".gwcom_", dir=str(dst_p.parent)))
    work = tmpdir / f"out{dst_p.suffix}"
    try:
        convert(Path(src), work)
        if work.exists() and work.stat().st_size > 0:
            os.replace(str(work), str(dst_p))
            return
        raise EngineError("COM 转换没有产出文件")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


class ComEngine(Engine):
    name = "com"
    label = "WPS / Microsoft Office"

    def available(self) -> bool:
        return office.com_available()

    def to_pdf(self, src: str, dst: str) -> None:
        _atomic(lambda s, w: office._com_to_watched(s, w, office.kind_of(s), True),
                src, dst)

    def to_docx(self, src: str, dst: str) -> None:
        _atomic(lambda s, w: office._com_to_watched(s, w, office.kind_of(s), False),
                src, dst)
