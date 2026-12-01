# -*- coding: utf-8 -*-
"""日志落盘：打包版是 console=False，出问题时只能靠文件追。

原来的问题是：core 里几十处 except 直接 pass，GUI 又是无控制台窗口，
用户在界面上只看到「没反应」，开发也拿不到任何线索。现在统一落到
``<数据目录>/app.log``，按 2 MB 轮转、留 3 份，用户可以在「帮助 → 打开
日志目录」里找到它。

调用点：CLI 入口 ``gwtyper/core/cli.py:main`` 与 ``gwtyper/main.py``、
``gongwen-qt/main.py`` 的 install_logger()。重复调用安全（只装一次）。
"""
from __future__ import annotations

import logging
import logging.handlers
import sys
from pathlib import Path

from . import sysenv

_log = logging.getLogger("gwtyper.core.logsetup")

FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
MAX_BYTES = 2 * 1024 * 1024
BACKUP_COUNT = 3
FILENAME = "app.log"

_installed = False
_path: Path | None = None


def log_file() -> Path:
    """日志文件路径（不保证已存在）。"""
    return sysenv.log_path(FILENAME)


def install(level: int = logging.DEBUG, console: bool = False,
            path: Path | None = None) -> Path:
    """装日志：文件（轮转）+ 可选控制台。

    文件记到 DEBUG：core 里那些「吞掉但留痕」的 except 都是 debug 级，
    打包版（console=False）出问题时这是唯一线索。控制台只记 INFO 以上，
    免得命令行刷屏。

    path 只给测试用；正常调用走数据目录。装不上（目录不可写）时退回只装
    控制台，绝不因为日志把程序拦在门口。
    """
    global _installed, _path
    target = Path(path) if path else log_file()
    if _installed:
        return _path or target

    root = logging.getLogger()
    fmt = logging.Formatter(FORMAT)

    # 只把自己家的日志开到 DEBUG：字体库 fontTools 在 DEBUG 下会疯狂刷屏，
    # 把有用的线索淹没。
    logging.getLogger("gwtyper").setLevel(logging.DEBUG)

    # 已经有人装过文件日志（Tk 版 gwtyper/main.py 的 install_logger 用
    # basicConfig 写过 error.log）：沿用那个文件，别让同一行日志写两处；
    # 但把根级别降到 DEBUG，否则 core 里那些 debug 留痕仍然看不到。
    existing = [h for h in root.handlers if isinstance(h, logging.FileHandler)]
    if existing:
        root.setLevel(level)
        _installed = True
        _path = Path(getattr(existing[0], "baseFilename", str(target)))
        return _path

    root.setLevel(level)

    handler: logging.Handler | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            str(target), maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT,
            encoding="utf-8")
    except OSError as exc:
        _log.warning("日志文件装不上（%s），只写控制台：%s", target, exc)

    if handler is not None:
        handler.setFormatter(fmt)
        handler.setLevel(logging.DEBUG)
        root.addHandler(handler)
    if console or handler is None:
        stream = logging.StreamHandler(sys.stderr)
        stream.setFormatter(fmt)
        stream.setLevel(logging.INFO)
        root.addHandler(stream)

    _installed = True
    _path = target
    return target


def reset_for_tests() -> None:
    """测试用：拆掉本模块装的 handler，允许重新 install。"""
    global _installed, _path
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
        try:
            h.close()
        except Exception as exc:  # noqa: BLE001
            _log.debug("已忽略异常：%s", exc)
    _installed = False
    _path = None
