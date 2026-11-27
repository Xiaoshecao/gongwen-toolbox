# -*- coding: utf-8 -*-
"""CLI 冒烟：``python -m gwtyper.main doctor`` 必须正常返回 0。

doctor 子命令会打印各 PDF 引擎与字体可用情况，是排查「为什么转不了」的入口，
也是验证入口程序（gwtyper.main）能被作为模块正常启动的最轻量方式。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_doctor_exit_zero():
    """doctor 自检命令退出码为 0（引擎缺失只影响能力，不影响自检本身）。"""
    proc = subprocess.run(
        [sys.executable, "-m", "gwtyper.main", "doctor"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert proc.returncode == 0, (
        "doctor 返回码非 0：\nSTDOUT:\n%s\nSTDERR:\n%s"
        % (proc.stdout[-2000:], proc.stderr[-2000:]))


def test_help_exit_zero():
    """无子命令时打印帮助并返回 0（入口可正常加载）。"""
    proc = subprocess.run(
        [sys.executable, "-m", "gwtyper.main", "-h"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    assert proc.returncode == 0, (
        "-h 返回码非 0：\nSTDOUT:\n%s\nSTDERR:\n%s"
        % (proc.stdout[-2000:], proc.stderr[-2000:]))
