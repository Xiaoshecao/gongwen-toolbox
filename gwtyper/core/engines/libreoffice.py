# -*- coding: utf-8 -*-
"""LibreOffice 引擎：包内自带的那份或系统安装的那份，都算。

实际调度（bundle / 系统 soffice / 调试用的 WPS for Linux）仍由 office.py
负责，这里只是把「非 COM 的外部引擎」收成一个引擎对象。
"""
from __future__ import annotations

from .. import office
from .base import Engine


def _bundle_ok() -> bool:
    try:
        from .. import lo_bundle

        return bool(lo_bundle.status()["usable"])
    except Exception:  # noqa: BLE001  探测失败按不可用处理
        return False


class LibreOfficeEngine(Engine):
    name = "libreoffice"
    label = "LibreOffice"

    def available(self) -> bool:
        try:
            eng = office.engine_name()
        except Exception:  # noqa: BLE001
            return False
        if eng == "com":
            # 装了 Office 也可能同时装了 LibreOffice，单独再探一次
            return bool(office.soffice()) or _bundle_ok()
        return eng in {"bundle", "libreoffice", "wps"}

    def to_pdf(self, src: str, dst: str) -> None:
        office.to_pdf(src, dst)

    def to_docx(self, src: str, dst: str) -> None:
        office.upgrade(src, dst)
