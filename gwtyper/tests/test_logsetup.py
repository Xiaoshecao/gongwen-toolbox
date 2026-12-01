# -*- coding: utf-8 -*-
"""日志落盘的行为测试：打包版没有控制台，文件日志是唯一的现场。"""
from __future__ import annotations

import logging

from gwtyper.core import logsetup


def _reset():
    logsetup.reset_for_tests()


def test_install_writes_file_and_keeps_debug(tmp_path):
    _reset()
    target = tmp_path / "sub" / "app.log"
    got = logsetup.install(path=target)
    assert got == target
    assert target.parent.is_dir()

    logging.getLogger("gwtyper.core.somewhere").debug("吞掉的异常：%s", "boom")
    for h in logging.getLogger().handlers:
        h.flush()

    text = target.read_text(encoding="utf-8")
    assert "吞掉的异常" in text, text
    assert "boom" in text
    _reset()


def test_install_is_idempotent(tmp_path):
    _reset()
    target = tmp_path / "app.log"
    first = logsetup.install(path=target)
    before = len(logging.getLogger().handlers)
    second = logsetup.install(path=tmp_path / "other.log")
    assert first == second == target          # 不重复装、不换文件
    assert len(logging.getLogger().handlers) == before
    _reset()


def test_rotation_is_configured(tmp_path):
    _reset()
    logsetup.install(path=tmp_path / "app.log")
    files = [h for h in logging.getLogger().handlers
             if isinstance(h, logging.handlers.RotatingFileHandler)]
    assert files, "应当装一个轮转文件 handler"
    h = files[0]
    assert h.maxBytes == logsetup.MAX_BYTES == 2 * 1024 * 1024
    assert h.backupCount == logsetup.BACKUP_COUNT == 3
    assert h.encoding.lower() == "utf-8"
    _reset()


def test_console_handler_only_when_asked(tmp_path):
    _reset()
    logsetup.install(path=tmp_path / "app.log")
    assert not any(isinstance(h, logging.StreamHandler)
                   and not isinstance(h, logging.FileHandler)
                   for h in logging.getLogger().handlers)
    _reset()
    logsetup.install(console=True, path=tmp_path / "app2.log")
    assert any(type(h) is logging.StreamHandler
               for h in logging.getLogger().handlers)
    _reset()


def test_falls_back_to_console_when_path_unusable(tmp_path):
    """目录不可写时不许抛异常（打包版不能因为日志起不来）。"""
    _reset()
    blocked = tmp_path / "afile"
    blocked.write_text("x", encoding="utf-8")
    # 把文件当目录用，mkdir 必失败
    got = logsetup.install(path=blocked / "app.log")
    assert got == blocked / "app.log"
    assert any(type(h) is logging.StreamHandler
               for h in logging.getLogger().handlers), "应当退回控制台"
    _reset()
