# -*- coding: utf-8 -*-
"""平台相关能力。

目前只有 Windows COM 的进程管理；非 Windows 下 win_com 内部检查 IS_WIN，
所有入口安全返回空实现，Linux/macOS 照常 import 不会出错。
"""
from __future__ import annotations

from .win_com import (  # noqa: F401
    _ALL_APPS,
    _PROGIDS,
    _cached_apps,
    _drop_app,
    _get_app,
    _tls,
    kill_zombies,
    release_apps,
)
