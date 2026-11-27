# -*- coding: utf-8 -*-
"""Windows COM 的进程/实例管理。

从 office.py 拆出来：这里只管「实例复用 + 残留清理」，不关心转什么格式。
非 Windows 平台上所有入口都安全空转（`kill_zombies()` 返回空列表，
`release_apps()` 无事可做，`_get_app` 抛一条中文错误）。
"""
from __future__ import annotations

import logging
import os
import threading

from ..sysenv import IS_WIN

log = logging.getLogger(__name__)

# 三类 Office 各有一组 ProgID：WPS 的在前，Microsoft Office 的在后
_PROGIDS = {
    "word": ["Word.Application", "KWPS.Application"],
    "excel": ["Excel.Application", "KET.Application"],
    "ppt": ["PowerPoint.Application", "KWPP.Application"],
}

# COM 的 STA 规定对象只能在自己创建的线程里用，所以缓存挂在 threading.local
_tls = threading.local()
_ALL_APPS: list = []            # 所有线程创建过的实例，退出/清理时兜底关掉
_ALL_APPS_LOCK = threading.Lock()


def _office_error(msg: str) -> Exception:
    """延迟取 office.OfficeError，避免 office ↔ platform 的循环导入。"""
    from ..office import OfficeError

    return OfficeError(msg)


def _cached_apps() -> dict:
    d = getattr(_tls, "apps", None)
    if d is None:
        d = {}
        _tls.apps = d
    return d


def _drop_app(kind: str) -> None:
    """把某个实例从缓存里摘掉并尝试退出。"""
    d = _cached_apps()
    app = d.pop(kind, None)
    if app is None:
        return
    try:
        app.Quit()
    except Exception:  # noqa: BLE001
        pass
    with _ALL_APPS_LOCK:
        _ALL_APPS[:] = [x for x in _ALL_APPS if x[1] is not app]


def _get_app(kind: str):
    """拿一个能用的实例：先试缓存（顺手探活），不行再新建。"""
    if not IS_WIN:
        raise _office_error("Windows COM 只在 Windows 上可用")
    import win32com.client  # noqa: WPS433

    d = _cached_apps()
    app = d.get(kind)
    if app is not None:
        try:
            _ = app.Version          # 探活：进程被杀掉这里会抛
            if kind == "ppt":
                app.Visible = True
            return app
        except Exception:  # noqa: BLE001
            d.pop(kind, None)
    last = None
    for progid in _PROGIDS[kind]:
        try:
            app = win32com.client.DispatchEx(progid)
            break
        except Exception as exc:  # noqa: BLE001
            last = exc
    else:
        raise _office_error(f"没有可用的 {kind} 办公软件：{last}")
    try:
        # WPS 演示在不可见时会拒绝打开文件，只能开窗口
        app.Visible = kind == "ppt"
    except Exception:  # noqa: BLE001
        pass
    try:
        app.DisplayAlerts = 0 if kind == "word" else False
    except Exception:  # noqa: BLE001
        pass
    d[kind] = app
    with _ALL_APPS_LOCK:
        _ALL_APPS.append((kind, app))
    return app


def release_apps() -> None:
    """退出本进程缓存的所有办公软件实例（转换跑完或退出程序时调）。"""
    for kind in list(_cached_apps().keys()):
        _drop_app(kind)


def kill_zombies() -> list[tuple[int, str]]:
    """清理没有窗口的 wps/et/wpp 残留进程。

    WPS 的 Quit() 经常不真退出，批量转换后会攒下一堆无窗口实例。判据很保守：
    只杀「没有主窗口标题」的，用户自己开着的文档（有标题）绝不碰。
    """
    if not IS_WIN:
        return []
    import csv as _csv
    import io as _io
    import subprocess as _sp

    # 1) 收集所有有可见标题的窗口 PID
    titled: set[int] = set()
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        CB = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _cb(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd):
                n = user32.GetWindowTextLengthW(hwnd)
                if n > 0:
                    pid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    titled.add(int(pid.value))
            return True

        user32.EnumWindows(CB(_cb), 0)
    except Exception as exc:  # noqa: BLE001
        log.warning("枚举窗口失败，跳过残留清理：%s", exc)
        return []

    # 2) 找目标进程
    names = {"wps.exe", "et.exe", "wpp.exe", "wpspdf.exe", "wpsoffice.exe"}
    try:
        out = _sp.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True,
                      timeout=20, creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0))
        text = out.stdout.decode("gbk", "replace")
    except Exception as exc:  # noqa: BLE001
        log.warning("tasklist 失败：%s", exc)
        return []
    killed: list[tuple[int, str]] = []
    for row in _csv.reader(_io.StringIO(text)):
        if len(row) < 2:
            continue
        name, pid_s = row[0].strip().lower(), row[1].strip()
        if name not in names or not pid_s.isdigit():
            continue
        pid = int(pid_s)
        if pid in titled or pid == os.getpid():
            continue
        try:
            _sp.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True,
                    timeout=10, creationflags=getattr(_sp, "CREATE_NO_WINDOW", 0))
            killed.append((pid, name))
        except Exception as exc:  # noqa: BLE001
            log.warning("结束 %s(%s) 失败：%s", name, pid, exc)
    if killed:
        log.info("清理无窗口办公进程：%s", killed)
    return killed
