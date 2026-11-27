# -*- coding: utf-8 -*-
"""引擎调度的薄封装。

合并、图片导出、老格式另存这些场景只需要「随便哪个外部引擎」，不必关心
具体是谁。真正「按偏好逐个尝试」的逻辑在这里，convert 的各个格式模块
只调这几个函数。
"""
from __future__ import annotations

import os

from ..engines import registry
from ..engines.base import EngineError


def _check(dst: str) -> bool:
    return os.path.exists(dst) and os.path.getsize(dst) > 0


def external_pdf(src: str, dst: str) -> str:
    """用外部引擎（COM / LibreOffice）转一个 PDF，返回实际用的引擎名。"""
    errors: list[str] = []
    for eng in registry.candidates("pdf", "external"):
        try:
            eng.to_pdf(src, dst)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{eng.name}：{exc}")
            continue
        if _check(dst):
            return eng.name
        errors.append(f"{eng.name}：没有产出文件")
    raise EngineError("；".join(errors) or "本机没有可用的外部转换引擎")


def upgrade(src: str, dst: str, kind: str = "docx") -> str:
    """把老格式另存为新格式（doc→docx / xls→xlsx / ppt→pptx）。"""
    errors: list[str] = []
    for eng in registry.candidates(kind, "external"):
        try:
            eng.to_docx(src, dst)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{eng.name}：{exc}")
            continue
        if _check(dst):
            return eng.name
        errors.append(f"{eng.name}：没有产出文件")
    raise EngineError("；".join(errors) or "本机没有可用的外部转换引擎")
