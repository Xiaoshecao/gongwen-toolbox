# -*- coding: utf-8 -*-
"""引擎登记表：按「可用性 + 用户偏好」给出候选顺序。

`select(kind)` 返回当前最该用的一个引擎；`candidates(kind, prefer)` 返回
按优先级排好的整串，convert 层按顺序试、失败就换下一个。
"""
from __future__ import annotations

from .base import Engine, EngineError, Unsupported  # noqa: F401  对外转发
from .com import ComEngine
from .libreoffice import LibreOfficeEngine
from .pure import PureEngine

_ENGINES = (ComEngine(), LibreOfficeEngine(), PureEngine())

# prefer == Options.pdf_engine：auto / pure / external
_ORDER: dict[str, tuple[str, ...]] = {
    "auto": ("com", "libreoffice", "pure"),
    "external": ("com", "libreoffice"),
    "pure": ("pure",),
}


def all_engines() -> list[Engine]:
    return list(_ENGINES)


def candidates(kind: str = "pdf", prefer: str = "auto") -> list[Engine]:
    """按偏好与可用性过滤后的引擎列表，顺序即尝试顺序。"""
    order = _ORDER.get(prefer, _ORDER["auto"])
    by_name = {e.name: e for e in _ENGINES}
    out: list[Engine] = []
    for name in order:
        eng = by_name[name]
        # 纯 Python 引擎只做「转 PDF」，另存新格式不在它的能力范围
        if name == "pure" and kind != "pdf":
            continue
        try:
            ok = bool(eng.available())
        except Exception:  # noqa: BLE001  探测失败按不可用处理
            ok = False
        if ok:
            out.append(eng)
    return out


def select(kind: str = "pdf", prefer: str = "auto") -> Engine | None:
    """返回首选引擎；一个都没有时返回 None。"""
    got = candidates(kind, prefer)
    return got[0] if got else None
